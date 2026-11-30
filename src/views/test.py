import os
from intasend import APIService

API_PUBLISHABLE_KEY = os.environ.get('INTASEND_PUBLISHABLE_KEY', '')
API_TOKEN = os.environ.get('INTASEND_API_TOKEN', '')
phone_number = int(os.environ.get('INTASEND_PHONE_NUMBER', '254995551118'))


if __name__ == '__main__':
    service = APIService(token=API_TOKEN, publishable_key=API_PUBLISHABLE_KEY, test=True)
    create_order = service.collect.mpesa_stk_push(
        phone_number=phone_number,
        email='test@example.com',
        amount=100,
        narrative='Purchase of items',
    )
    print(create_order)
