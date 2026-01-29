import os
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()
uri = os.getenv('MONGO_URI')
print('MONGO_URI set:', bool(uri))
print('MONGO_URI (masked):', uri.replace(os.getenv('MONGO_URI').split(':')[2], '***') if uri and ':' in uri else uri)

try:
    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    info = client.server_info()
    print('Connected. MongoDB server info:', info.get('version'))
except Exception as e:
    print('Connection failed:', type(e).__name__, str(e))
