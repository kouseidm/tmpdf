import sys

import customtkinter as ctk

from core.instancia import ServidorInstancia, enviar_a_instancia_activa
from ui import tema
from ui.app import App
from ui.rueda import instalar as instalar_rueda


def main() -> None:
    ruta_inicial = sys.argv[1] if len(sys.argv) > 1 else None
    if enviar_a_instancia_activa(ruta_inicial):
        return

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
        servidor_instancia.cerrar()


if __name__ == "__main__":
    main()
