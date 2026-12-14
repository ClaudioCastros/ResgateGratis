"""Garante que só uma execução do app rode por vez (atalho de inicialização + tarefa diária + menu)."""
from __future__ import annotations

import msvcrt
import os

from .config import DADOS


class JaEmExecucao(RuntimeError):
    pass


class Trava:
    def __init__(self) -> None:
        self._arquivo = None

    def __enter__(self) -> "Trava":
        DADOS.mkdir(parents=True, exist_ok=True)
        self._arquivo = open(DADOS / "execucao.lock", "a+b")
        try:
            self._arquivo.seek(0)
            msvcrt.locking(self._arquivo.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self._arquivo.close()
            self._arquivo = None
            raise JaEmExecucao("O Resgate Grátis já está em execução em outra janela.") from None
        self._arquivo.seek(0)
        self._arquivo.truncate()
        self._arquivo.write(str(os.getpid()).encode())
        self._arquivo.flush()
        return self

    def __exit__(self, *_exc) -> None:
        if self._arquivo is not None:
            try:
                self._arquivo.seek(0)
                msvcrt.locking(self._arquivo.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            self._arquivo.close()
            self._arquivo = None
