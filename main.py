from fastapi import FastAPI, Depends, Request, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
import httpx
import json
import base64
import hashlib

from database import engine, get_db, Base
import models
from liqpay_utils import generate_liqpay_data_and_signature, LIQPAY_PRIVATE_KEY

# Створюємо таблиці в базі даних
Base.metadata.create_all(bind=engine)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

TG_BOT_TOKEN = "7861762651:AAH_DWV48xXA2jYbtcsdF4VbbTv_PImV3kM"
TG_CHAT_ID = "776420247"

class OrderCreate(BaseModel):
    name: str
    phone: str
    city: str
    delivery: str
    branch: str
    items: str
    total: float

async def send_telegram_message(text: str):
    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
    async with httpx.AsyncClient() as client:
        await client.post(url, json={"chat_id": TG_CHAT_ID, "text": text})

@app.get("/")
def read_root():
    return FileResponse("index.html")

@app.get("/admin")
def read_admin():
    return FileResponse("admin.html")

@app.post("/api/orders")
async def create_order(order: OrderCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    delivery_full = f"{order.delivery} (Відділення: {order.branch})"
    new_order = models.Order(
        customer_name=order.name,
        phone=order.phone,
        city=order.city,
        delivery_info=delivery_full,
        items=order.items,
        total_amount=order.total
    )
    db.add(new_order)
    db.commit()
    db.refresh(new_order)

    tg_msg = (
        f"🎣 НОВЕ ЗАМОВЛЕННЯ #{new_order.id} (ОЧІКУЄ ОПЛАТИ)\n\n"
        f"👤 {new_order.customer_name}\n"
        f"📞 {new_order.phone}\n"
        f"🏙️ {new_order.city}\n"
        f"📦 {new_order.delivery_info}\n\n"
        f"🛒 {new_order.items}\n"
        f"💰 Сума: {new_order.total_amount} ₴"
    )
    background_tasks.add_task(send_telegram_message, tg_msg)

    YOUR_DOMAIN = "http://localhost:8000" 
    data, signature = generate_liqpay_data_and_signature(
        order_id=str(new_order.id),
        amount=new_order.total_amount,
        description=f"Оплата замовлення #{new_order.id}",
        result_url=f"{YOUR_DOMAIN}/", 
        server_url=f"{YOUR_DOMAIN}/api/liqpay/callback"
    )

    return {
        "status": "success",
        "order_id": new_order.id,
        "payment_url": f"https://www.liqpay.ua/api/3/checkout?data={data}&signature={signature}"
    }

@app.post("/api/liqpay/callback")
async def liqpay_callback(request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    form = await request.form()
    data = form.get("data")
    signature = form.get("signature")

    sign_string = LIQPAY_PRIVATE_KEY + data + LIQPAY_PRIVATE_KEY
    expected_signature = base64.b64encode(hashlib.sha1(sign_string.encode('utf-8')).digest()).decode('utf-8')
    
    if signature != expected_signature:
        return {"status": "error", "message": "Invalid signature"}

    decoded_data = json.loads(base64.b64decode(data).decode('utf-8'))
    order_id = decoded_data.get("order_id")
    status = decoded_data.get("status")

    if status in ['success', 'wait_accept', 'sandbox']:
        order = db.query(models.Order).filter(models.Order.id == int(order_id)).first()
        if order and order.status != "paid":
            order.status = "paid"
            db.commit()

            tg_msg = f"✅ ЗАМОВЛЕННЯ #{order.id} ОПЛАЧЕНО!\nСума: {order.total_amount} ₴"
            background_tasks.add_task(send_telegram_message, tg_msg)

    return {"status": "ok"}

@app.get("/api/admin/orders")
def get_orders(db: Session = Depends(get_db)):
    return db.query(models.Order).order_by(models.Order.created_at.desc()).all()