import asyncio
from collections import defaultdict


class PubSub:
    def __init__(self) -> None:
        self._channels: dict[str, set[asyncio.Queue]] = defaultdict(set)

    def subscribe(self, channel: str, queue: asyncio.Queue) -> None:
        self._channels[channel].add(queue)

    def unsubscribe(self, channel: str, queue: asyncio.Queue) -> None:
        subscribers = self._channels.get(channel)
        if subscribers is None:
            return
        subscribers.discard(queue)
        if not subscribers:
            del self._channels[channel]

    def unsubscribe_all(self, queue: asyncio.Queue, channels: set[str]) -> None:
        for channel in channels:
            self.unsubscribe(channel, queue)

    def subscribers(self, channel: str) -> int:
        return len(self._channels.get(channel, ()))

    def publish(self, channel: str, message: str) -> None:
        for queue in self._channels.get(channel, ()):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            queue.put_nowait(message)


broker = PubSub()
