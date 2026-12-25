from .base import Loja, Oferta, Resultado
from .epic import Epic
from .gog import Gog
from .luna import Luna
from .steam import Steam

LOJAS: dict[str, type[Loja]] = {"steam": Steam, "epic": Epic, "gog": Gog, "luna": Luna}

__all__ = ["LOJAS", "Loja", "Oferta", "Resultado"]
