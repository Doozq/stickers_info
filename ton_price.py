import requests
from datetime import datetime

def get_ton_price(date, vs_currency='usd'):
    """
    Получает цену TON (Toncoin) на указанную дату
    
    Args:
        date (str or datetime): Дата в формате 'YYYY-MM-DD' или объект datetime
        vs_currency (str): Валюта для цены (по умолчанию 'usd')
    
    Returns:
        float: Цена TON на указанную дату
        None: Если данные не найдены или произошла ошибка
    """
    
    # Конвертируем дату в нужный формат
    if isinstance(date, str):
        try:
            date_obj = datetime.strptime(date, '%Y-%m-%d')
        except ValueError:
            print("Неверный формат даты. Используйте 'YYYY-MM-DD'")
            return None
    elif isinstance(date, datetime):
        date_obj = date
    else:
        print("Дата должна быть строкой в формате 'YYYY-MM-DD' или объектом datetime")
        return None
    
    # Форматируем дату для API CoinGecko (DD-MM-YYYY)
    formatted_date = date_obj.strftime('%d-%m-%Y')
    
    # URL для API CoinGecko (историческая цена)
    url = f"https://api.coingecko.com/api/v3/coins/the-open-network/history"
    
    params = {
        'date': formatted_date,
        'localization': 'false'
    }
    
    try:
        # Делаем запрос к API
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        
        data = response.json()
        
        # Извлекаем цену
        if 'market_data' in data and 'current_price' in data['market_data']:
            price = data['market_data']['current_price'].get(vs_currency.lower())
            if price:
                return float(price)
        
        print(f"Данные о цене TON на {date} не найдены")
        return None
        
    except requests.exceptions.RequestException as e:
        print(f"Ошибка при запросе к API: {e}")
        return None
    except ValueError as e:
        print(f"Ошибка при парсинге JSON: {e}")
        return None
    except Exception as e:
        print(f"Неожиданная ошибка: {e}")
        return None