from django.urls import re_path
from channels.generic.websocket import AsyncJsonWebsocketConsumer

class LogConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        await self.accept()
        await self.send_json({"status": "connected"})

websocket_urlpatterns = [re_path(r"^ws/$", LogConsumer.as_asgi())]
