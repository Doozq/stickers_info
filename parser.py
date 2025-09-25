import asyncio
from curl_cffi import requests, Response
from typing import Literal, List, Dict
from datetime import datetime, timedelta

import logging


class Parser:
    
    def __init__(self) -> None:
        self.name: str = None
        self.HEADERS: Dict = None
        self.base_URL: str = None
        self.delay: timedelta = None
        self.last_request: datetime = None
        self.logger: logging.Logger = None
    
    async def init_session(self) -> None:
        """Инициализация HTTP сессии"""
        try:
            
            self.session = requests.AsyncSession(
                headers=self.HEADERS, 
                impersonate="chrome", 
                timeout=2
            )
            
            self.logger.info(f"✅ {self.name} сессия успешно инициализирована")
            
        except Exception as e:
            self.logger.error(f"Ошибка инициализации {self.name} сессии: {e}", exc_info=True)
            raise e
    
    async def close_session(self) -> None:
        """Закрытие HTTP сессии"""
        try:
            if self.session:
                await self.session.close()
                self.logger.info(f"{self.name} сессия закрыта")
        except Exception as e:
            self.logger.error(f"Ошибка при закрытии {self.name} сессии: {e}")
    
    async def request(self, url: str, method: Literal["get", "post"], **kwargs) -> Response:
        """Делает hhtp запрос

        Args:
            url (str):
            method (Literal[&quot;get&quot;, &quot;post&quot;]):

        Returns:
            Response:
        """
        
        full_url = self.base_URL + url
        
        for attempt in range(1, 4):
            try:
                while datetime.now() - self.last_request < self.delay:
                    # задержка запросов
                    pass
            
                if method == "get":
                    response: Response = await self.session.get(full_url, **kwargs)
                elif method == "post":
                    response: Response = await self.session.post(full_url, **kwargs)
                else:
                    raise ValueError(f"Неподдерживаемый HTTP метод: {method}")
                
                self.last_request = datetime.now()

                if response.status_code == 200:
                    result = response.json()
                    if "errorCode" in result and result["errorCode"] == "invalid_auth_token":
                        self.logger.warning(f"{self.name} Токен авторизации устарел. Попытка №{attempt}")
                        await self.auth()
                    else:
                        return result
                elif response.status_code == 403 or response.status_code == 401:
                    self.logger.warning(f"{self.name} Получен статус {response.status_code} при запросе. Попытка №{attempt}")
                    await self.auth()
                elif response.status_code == 429:
                    self.logger.warning(f"{self.name} Получен статус 429 при запросе. Попытка №{attempt}")
                    await asyncio.sleep(2)
                else:
                    self.logger.warning(f"{self.name} Получен статус {response.status_code} при запросе. {response.text}. Попытка №{attempt}")
            
            except Exception as e:
                self.logger.warning(f"{self.name} Попытка №{attempt} выполнить запрос не успешна: {e}")

        self.logger.error(f"{self.name} Не удалось выполнить запрос после всех попыток: {full_url}")