import sys

import customtkinter as ctk

from ui.app import App
from ui.rueda import instalar as instalar_rueda


def main() -> None:
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")
    app = App()

    instalar_rueda(app)

    if len(sys.argv) > 1:
        ruta = sys.argv[1]
        app.after(300, lambda: app._abrir_ruta(ruta))

    app.mainloop()


if __name__ == "__main__":
    main()
