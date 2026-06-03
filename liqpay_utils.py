import base64
import hashlib
import json

LIQPAY_PUBLIC_KEY = "sandbox_i94631621702"
LIQPAY_PRIVATE_KEY = "sandbox_6OZALPBq8KLQG3aIkyThfCl5rbjWwr5IqXIjLGFg"

def generate_liqpay_data_and_signature(order_id: str, amount: float, description: str, result_url: str, server_url: str):
    params = {
        "action": "pay",
        "amount": amount,
        "currency": "UAH",
        "description": description,
        "order_id": order_id,
        "version": "3",
        "public_key": LIQPAY_PUBLIC_KEY,
        "result_url": result_url,
        "server_url": server_url
    }
    
    json_string = json.dumps(params)
    data = base64.b64encode(json_string.encode('utf-8')).decode('utf-8')
    
    sign_string = LIQPAY_PRIVATE_KEY + data + LIQPAY_PRIVATE_KEY
    signature = base64.b64encode(hashlib.sha1(sign_string.encode('utf-8')).digest()).decode('utf-8')
    
    return data, signature