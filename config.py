import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

API_BASE_URL = 'https://www.longtermtrends.net'

#change to this if you want to test with local longtermtrends container
# API_BASE_URL = os.getenv("API_BASE_URL",'https://www.longtermtrends.net')

SECRET_KEY = os.getenv("SECRET_KEY")
DEBUG = os.getenv("DEBUG", "False").lower() == "true"
ENCRYPTION_KEY = "02SdBUEYtLQ#SXBdr0T%L!uicZt73xBU!u1*MzvX1*3@6PEq"