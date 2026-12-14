"""Ponto de entrada do executável (PyInstaller)."""
import sys

from resgategratis._console import preparar

preparar()  # UTF-8 antes de o rich criar o console

from resgategratis.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
