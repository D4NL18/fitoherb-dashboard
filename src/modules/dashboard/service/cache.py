"""Cache em memória com TTL por natureza do período e single-flight por chave (P-192, ADR-011 D7).
Requisições concorrentes à mesma chave aguardam a carga em andamento (inclusive na recarga de entrada expirada);
erros de carga não são cacheados. A evicção nunca descarta uma chave em carga ou com threads à espera, e um `clear()`
durante uma carga impede que o resultado antigo volte ao cache."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, Dict, Optional, Tuple

TTL_TODAY_SECONDS = 60
TTL_CURRENT_PERIOD_SECONDS = 300
TTL_CLOSED_PERIOD_SECONDS = 6 * 3600
MAX_ENTRIES = 256


def ttl_for_range(range_end: date, today: date) -> int:
    """Período corrente (termina hoje ou depois) = 5 min; períodos fechados = 6 h."""
    return TTL_CURRENT_PERIOD_SECONDS if range_end >= today else TTL_CLOSED_PERIOD_SECONDS


@dataclass
class _Entry:
    value: Any
    loaded_at: float


@dataclass
class _KeySlot:
    """Trava da chave + quantas threads a usam (em carga ou aguardando); só sem usuários o slot pode ser descartado."""

    lock: threading.Lock = field(default_factory=threading.Lock)
    users: int = 0


class SingleFlightCache:
    """Cache TTL thread-safe; `clock` é injetável para testes determinísticos."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, max_entries: int = MAX_ENTRIES) -> None:
        self._clock = clock
        self._max_entries = max_entries
        self._entries: Dict[Any, _Entry] = {}
        self._slots: Dict[Any, _KeySlot] = {}
        self._generation = 0
        self._guard = threading.Lock()

    def _acquire_slot(self, key: Any) -> _KeySlot:
        with self._guard:
            slot = self._slots.setdefault(key, _KeySlot())
            slot.users += 1
            return slot

    def _release_slot(self, key: Any, slot: _KeySlot) -> None:
        with self._guard:
            slot.users -= 1
            if slot.users == 0 and key not in self._entries and self._slots.get(key) is slot:
                del self._slots[key]  # carga falhou ou foi descartada: não acumula travas órfãs

    def _fresh(self, key: Any, ttl_seconds: float) -> Tuple[bool, Any, float]:
        entry = self._entries.get(key)
        if entry is None:
            return False, None, 0.0
        age = self._clock() - entry.loaded_at
        return age < ttl_seconds, entry.value, age

    def _evictable_oldest(self) -> Optional[Any]:
        """Entrada mais antiga cuja chave não está em carga nem tem threads aguardando."""
        idle = [k for k in self._entries if (k not in self._slots or self._slots[k].users == 0)]
        return min(idle, key=lambda k: self._entries[k].loaded_at) if idle else None

    def _store(self, key: Any, value: Any, generation: int) -> None:
        with self._guard:
            if generation != self._generation:
                return  # `clear()` ocorreu durante a carga: o valor pode estar obsoleto
            if key not in self._entries and len(self._entries) >= self._max_entries:
                oldest = self._evictable_oldest()
                if oldest is not None:
                    del self._entries[oldest]
                    self._slots.pop(oldest, None)
            self._entries[key] = _Entry(value, self._clock())

    def get_or_load(self, key: Any, ttl_seconds: float, loader: Callable[[], Any]) -> Tuple[Any, int]:
        """Devolve `(valor, idade_em_segundos)`; só uma thread executa `loader` por chave expirada."""
        fresh, value, age = self._fresh(key, ttl_seconds)
        if fresh:
            return value, int(age)
        slot = self._acquire_slot(key)
        try:
            with slot.lock:
                fresh, value, age = self._fresh(key, ttl_seconds)
                if fresh:
                    return value, int(age)
                generation = self._generation
                loaded = loader()
                self._store(key, loaded, generation)
                return loaded, 0
        finally:
            self._release_slot(key, slot)

    def clear(self) -> None:
        with self._guard:
            self._generation += 1
            self._entries.clear()
            for key in [k for k, slot in self._slots.items() if slot.users == 0]:
                del self._slots[key]
