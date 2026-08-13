from __future__ import annotations
import asyncio, time
from dataclasses import dataclass
from typing import Awaitable, Callable, TypeVar
T=TypeVar('T')

async def retry_async(operation:Callable[[],Awaitable[T]],attempts:int=3,base_delay:float=.03,timeout:float=3.0)->tuple[T,int]:
    last=None
    for attempt in range(attempts):
        try:return await asyncio.wait_for(operation(),timeout=timeout),attempt
        except Exception as exc:
            last=exc
            if attempt+1<attempts: await asyncio.sleep(base_delay*(2**attempt))
    assert last is not None; raise last

@dataclass
class CircuitBreaker:
    threshold:int=3; reset_seconds:float=10.0; failures:int=0; opened_at:float=0.0
    def allow(self)->bool:
        if self.failures < self.threshold:return True
        if time.monotonic()-self.opened_at>=self.reset_seconds:self.failures=0;return True
        return False
    def success(self):self.failures=0;self.opened_at=0
    def failure(self):
        self.failures+=1
        if self.failures>=self.threshold:self.opened_at=time.monotonic()

class Bulkhead:
    def __init__(self,limit:int=8):self._semaphore=asyncio.Semaphore(limit)
    async def run(self,operation:Callable[[],Awaitable[T]])->T:
        async with self._semaphore:return await operation()
