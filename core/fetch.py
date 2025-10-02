import base64
import pandas as pd
import requests
import json
import streamlit as st
import time
from base64 import b64decode
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import padding
import hashlib

from config import ENCRYPTION_KEY

def decode_base64_data(encoded_data):
    """Decodes a list of [base64_date, base64_value] pairs."""
    decoded_list = []
    for date_b64, value_b64 in encoded_data:
        try:
            date_str = base64.b64decode(date_b64).decode('utf-8')
            value_str = base64.b64decode(value_b64).decode('utf-8')
            value_float = float(value_str)
            decoded_list.append([date_str, value_float])
        except (base64.binascii.Error, UnicodeDecodeError, ValueError) as e:
            pass
    return decoded_list

def decrypt_value(encrypted_value):
    """Decrypt a value using AES decryption with the provided key."""


    

    try:
        # Base64 decode the encrypted value
        combined = b64decode(encrypted_value)

        # Extract IV (first 16 bytes) and encrypted data
        iv = combined[:16]
        encrypted_data = combined[16:]

        # Create a key from the encryption key (hash it to get 32 bytes for AES-256)
        key = hashlib.sha256(ENCRYPTION_KEY.encode()).digest()

        # Create cipher
        cipher = Cipher(algorithms.AES(key), modes.CBC(iv), backend=default_backend())
        decryptor = cipher.decryptor()

        # Decrypt the data
        padded_data = decryptor.update(encrypted_data) + decryptor.finalize()

        # Unpad the data
        unpadder = padding.PKCS7(128).unpadder()
        data = unpadder.update(padded_data) + unpadder.finalize()

        # Convert back to string
        return data.decode("utf-8")

    except Exception as e:
        print(f"Error decrypting value: {e}")
        # Fallback to base64 decoding if decryption fails
        try:
            return b64decode(encrypted_value).decode()
        except:
            return encrypted_value


def decrypted_blob(blob):
    """
    Decrypt a blob in the new format {"payload": "<encrypted_json>"} or old array format.
    """
    if isinstance(blob, dict) and "payload" in blob:
        plaintext = decrypt_value(blob["payload"])
        return json.loads(plaintext)
    else:
        
        return [[decrypt_value(x[0]), decrypt_value(x[1])] for x in blob]

@st.cache_data
def fetch_and_decode(url, column_name, retries=3, initial_backoff=1):
    """Fetches data from a URL, decodes it, and returns a Pandas DataFrame with retries."""

    backoff = initial_backoff
    for attempt in range(retries + 1):
        try:
            response = requests.get(url, timeout=30) 
            response.raise_for_status() # Check for HTTP errors (4xx or 5xx)
            encoded_data = response.json()
            decoded_data = decode_base64_data(encoded_data)
            if not decoded_data:

                return None # No point retrying if decoding fails
            df = pd.DataFrame(decoded_data, columns=['Date', column_name])
            df['Date'] = pd.to_datetime(df['Date'])
            df = df.set_index('Date')

            return df # Success, exit retry loop
        
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as e:

            if attempt < retries:

                time.sleep(backoff)
                backoff *= 2 # Exponential backoff
            else:

                return None
                
        except requests.exceptions.HTTPError as e:
            # Non-transient HTTP errors (e.g., 404 Not Found, 403 Forbidden)

            return None # Don't retry on client/server errors like 404
            
        except requests.exceptions.RequestException as e:
            # Other request exceptions (e.g., Invalid URL)

            return None # Don't retry on fundamental request issues
            
        except json.JSONDecodeError as e:

            return None # Don't retry if content is not JSON
            
        except Exception as e:

            return None # Don't retry on unexpected errors
            
    # Should theoretically not be reached if logic is correct, but as a fallback:

    return None
