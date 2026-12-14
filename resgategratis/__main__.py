from ._console import preparar

preparar()  # UTF-8 antes de o rich criar o console

from .cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
