from .base import Loja, Oferta, Resultado
from .epic import Epic
from .gog import Gog
from .steam import Steam

LOJAS: dict[str, type[Loja]] = {"steam": Steam, "epic": Epic, "gog": Gog}

__all__ = ["LOJAS", "Loja", "Oferta", "Resultado"]
