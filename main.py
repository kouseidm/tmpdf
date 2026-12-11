import sys

import customtkinter as ctk

from core.instancia import ServidorInstancia, enviar_a_instancia_activa
from ui import tema
from ui.app import App
from ui.rueda import instalar as instalar_rueda


def main() -> None:
    argumentos = sys.argv[1:]
    nueva_ventana = "--new-window" in argumentos
    rutas = [arg for arg in argumentos if arg != "--new-window"]
    ruta_inicial = rutas[0] if rutas else None
    if not nueva_ventana and enviar_a_instancia_activa(ruta_inicial):
        return

    servidor_instancia = None
    if not nueva_ventana:
        servidor_instancia = ServidorInstancia()
        servidor_instancia.iniciar()

    ctk.set_appearance_mode(tema.MODO)
    ctk.set_default_color_theme("blue")
    app = App(servidor_instancia=servidor_instancia)

    instalar_rueda(app)

    if ruta_inicial:
        app.after(300, lambda: app._abrir_ruta(ruta_inicial))

    try:
        app.mainloop()
    finally:
        if servidor_instancia is not None:
            servidor_instancia.cerrar()


if __name__ == "__main__":
    main()
