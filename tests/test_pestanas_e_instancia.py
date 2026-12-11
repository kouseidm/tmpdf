import json
import os
import socket
import tempfile
import unittest
from unittest.mock import patch

import customtkinter as ctk
import pymupdf as fitz

from core import ajustes
from core.instancia import ServidorInstancia, enviar_a_instancia_activa
from ui import tema
from ui.app import App


def _crear_pdf_prueba(ruta: str, texto: str = "Hola") -> None:
    doc = fitz.open()
    pagina = doc.new_page()
    pagina.insert_text((72, 72), texto)
    doc.save(ruta)
    doc.close()


class TestInstanciaUnica(unittest.TestCase):
    def test_envio_y_recepcion_con_token_valido(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            estado = os.path.join(tmp, "instancia.json")
            servidor = ServidorInstancia(ruta_estado=estado)
            self.assertTrue(servidor.iniciar())
            try:
                ruta_pdf = os.path.join(tmp, "demo.pdf")
                self.assertTrue(enviar_a_instancia_activa(ruta_pdf, ruta_estado=estado))
                self.assertTrue(enviar_a_instancia_activa(None, ruta_estado=estado))

                pendientes = servidor.pendientes()
                self.assertEqual(
                    pendientes,
                    [("abrir", os.path.abspath(ruta_pdf)), ("enfocar", None)],
                )
            finally:
                servidor.cerrar()
            self.assertFalse(os.path.exists(estado))

    def test_rechaza_token_invalido_y_limpia_archivo_huerfano(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            estado = os.path.join(tmp, "instancia.json")
            servidor = ServidorInstancia(ruta_estado=estado)
            self.assertTrue(servidor.iniciar())
            try:
                with socket.create_connection(("127.0.0.1", servidor.puerto), timeout=1.0) as sock:
                    sock.sendall(
                        (json.dumps({"token": "incorrecto", "accion": "enfocar"}) + "\n").encode("utf-8")
                    )
                    resp = sock.recv(64)
                self.assertEqual(resp.strip(), b"ERR")
                self.assertEqual(servidor.pendientes(), [])
            finally:
                servidor.cerrar()

            # Simula un archivo huérfano apuntando a un puerto cerrado
            with open(estado, "w", encoding="utf-8") as f:
                json.dump({"pid": 999999, "puerto": servidor.puerto, "token": "viejo"}, f)
            self.assertFalse(enviar_a_instancia_activa("x.pdf", ruta_estado=estado, timeout=0.3))
            self.assertFalse(os.path.exists(estado))


class TestNavegacionPestanasApp(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.pdf1 = os.path.join(self._tmp.name, "uno.pdf")
        self.pdf2 = os.path.join(self._tmp.name, "dos.pdf")
        self.pdf3 = os.path.join(self._tmp.name, "tres.pdf")
        _crear_pdf_prueba(self.pdf1, "Documento 1")
        _crear_pdf_prueba(self.pdf2, "Documento 2")
        _crear_pdf_prueba(self.pdf3, "Documento 3")

        self._modo_original = tema.MODO
        ctk.set_appearance_mode("light")
        tema.aplicar("light")

        self._p_agregar = patch.object(ajustes, "agregar_reciente", return_value=None)
        self._p_leer_rec = patch.object(ajustes, "leer_recientes", return_value=[])
        self._p_guardar_modo = patch.object(ajustes, "guardar_modo", return_value=None)
        self._p_agregar.start()
        self._p_leer_rec.start()
        self._p_guardar_modo.start()

        self.estado_inst = os.path.join(self._tmp.name, "instancia.json")
        self.servidor = ServidorInstancia(ruta_estado=self.estado_inst)
        self.servidor.iniciar()

        self.app = App(servidor_instancia=self.servidor)
        self.app.withdraw()
        self.app.update()

    def tearDown(self) -> None:
        try:
            with patch("ui.app.messagebox.askyesnocancel", return_value=False):
                if self.app.winfo_exists():
                    self.app._al_salir()
        except Exception:
            pass
        self.servidor.cerrar()
        tema.aplicar(self._modo_original)
        ctk.set_appearance_mode(self._modo_original)
        self._p_agregar.stop()
        self._p_leer_rec.stop()
        self._p_guardar_modo.stop()
        self._tmp.cleanup()

    def test_abrir_multiples_pdfs_sin_duplicados_y_navegar(self) -> None:
        self.app._abrir_ruta(self.pdf1)
        self.app._abrir_ruta(self.pdf2)
        self.app.update()

        self.assertEqual(len(self.app._pestanas), 2)
        self.assertEqual(len(self.app.barra_pestanas._items), 2)
        self.assertEqual(self.app.documento.ruta, os.path.abspath(self.pdf2))

        # Reabrir pdf1 enfoca la pestaña existente en vez de duplicarla
        id_tab1 = self.app._pestanas[0].id
        self.app._abrir_ruta(self.pdf1)
        self.app.update()
        self.assertEqual(len(self.app._pestanas), 2)
        self.assertEqual(self.app._pestana_activa_id, id_tab1)
        self.assertEqual(self.app.documento.ruta, os.path.abspath(self.pdf1))

        # Ir a Inicio y abrir una herramienta conserva las pestañas abiertas
        self.app.ir_a_inicio()
        self.app.update()
        self.assertEqual(self.app._modo_vista, "inicio")
        self.assertIsNone(self.app.documento)
        self.assertEqual(len(self.app._pestanas), 2)

        self.app.abrir_unir()
        self.app.update()
        self.assertEqual(self.app._modo_vista, "unir")
        self.assertEqual(len(self.app._pestanas), 2)

        self.app.cerrar_unir()
        self.app.update()
        self.assertEqual(self.app._modo_vista, "inicio")
        self.app._activar_pestana(id_tab1)
        self.app.update()
        self.assertEqual(self.app.documento.ruta, os.path.abspath(self.pdf1))

    def test_modificado_cambio_modo_y_cierre_pestana(self) -> None:
        self.app._abrir_ruta(self.pdf1)
        self.app._abrir_ruta(self.pdf2)
        self.app.update()

        tab1 = self.app._pestanas[0]
        tab2 = self.app._pestanas[1]
        self.app._activar_pestana(tab1.id)
        tab1.documento.rotar_paginas([0], 90)
        self.app.update()

        self.assertTrue(tab1.documento.modificado)
        item1 = self.app.barra_pestanas._items[tab1.id]
        self.assertTrue(item1._titulo_lbl.cget("text").startswith("• "))

        # Cambio de modo claro -> oscuro conserva ambas pestañas y cambios sin guardar
        self.app._aplicar_modo_contrario()
        self.app.update()
        self.assertEqual(len(self.app._pestanas), 2)
        self.assertEqual(self.app._pestana_activa_id, tab1.id)
        self.assertTrue(self.app._pestanas[0].documento.modificado)

        # Cancelar cierre conserva la pestaña modificada
        with patch("ui.app.messagebox.askyesnocancel", return_value=None):
            cerrada = self.app.cerrar_pestana(tab1.id)
        self.assertFalse(cerrada)
        self.assertEqual(len(self.app._pestanas), 2)

        # Descartar cierre la elimina y activa tab2
        with patch("ui.app.messagebox.askyesnocancel", return_value=False):
            cerrada = self.app.cerrar_pestana(tab1.id)
        self.assertTrue(cerrada)
        self.assertEqual(len(self.app._pestanas), 1)
        self.assertEqual(self.app._pestana_activa_id, tab2.id)

    def test_instancia_unica_abre_pdf_en_nueva_pestana(self) -> None:
        self.app._abrir_ruta(self.pdf1)
        self.app.update()
        self.assertEqual(len(self.app._pestanas), 1)

        self.assertTrue(enviar_a_instancia_activa(self.pdf3, ruta_estado=self.estado_inst))
        self.app._revisar_instancia()
        self.app.update()

        self.assertEqual(len(self.app._pestanas), 2)
        self.assertEqual(self.app.documento.ruta, os.path.abspath(self.pdf3))

    def test_navegacion_relativa_y_guardar_sin_colision(self) -> None:
        self.app._abrir_ruta(self.pdf1)
        self.app._abrir_ruta(self.pdf2)
        self.app.update()

        tab1, tab2 = self.app._pestanas[0], self.app._pestanas[1]
        self.assertEqual(self.app._pestana_activa_id, tab2.id)

        self.app._cambiar_pestana_relativa(+1)
        self.assertEqual(self.app._pestana_activa_id, tab1.id)

        self.app._cambiar_pestana_relativa(-1)
        self.assertEqual(self.app._pestana_activa_id, tab2.id)

        # No permite sobrescribir desde Guardar como un archivo abierto en otra pestaña
        with patch("ui.app.messagebox.showerror") as mock_err:
            guardado = self.app._guardar_en_pestana(tab2, self.pdf1)
        self.assertFalse(guardado)
        mock_err.assert_called_once()

    def test_reordenar_y_separar_pestana(self) -> None:
        self.app._abrir_ruta(self.pdf1)
        self.app._abrir_ruta(self.pdf2)
        self.app._abrir_ruta(self.pdf3)
        self.app.update()

        ids = [p.id for p in self.app._pestanas]
        self.app._reordenar_pestana(ids[0], 2)
        self.assertEqual([p.id for p in self.app._pestanas], [ids[1], ids[2], ids[0]])
        self.assertEqual(self.app.barra_pestanas._orden, [ids[1], ids[2], ids[0]])

        with patch("ui.app.subprocess.Popen") as lanzar:
            self.app._separar_pestana(ids[1])

        lanzar.assert_called_once()
        comando = lanzar.call_args.args[0]
        self.assertIn("--new-window", comando)
        self.assertEqual(comando[-1], os.path.abspath(self.pdf2))
        self.assertNotIn(ids[1], [p.id for p in self.app._pestanas])


if __name__ == "__main__":
    unittest.main()
