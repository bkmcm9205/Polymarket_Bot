"""
Polymarket L1/L2 authentication wrapper.
Handles EIP-712 signing for API key creation and HMAC for trading sessions.
"""
import os
import logging
from dotenv import load_dotenv
from py_clob_client.client import ClobClient
from py_clob_client.clob_types import ApiCreds
from config import settings

logger = logging.getLogger(__name__)

load_dotenv(os.path.join(os.path.dirname(__file__), '..', 'config', '.env'))


def get_private_key() -> str:
    pk = os.getenv("PK")
    if not pk:
        raise ValueError("PK not set in .env — export your Polymarket wallet private key")
    return pk


def get_funder_address() -> str | None:
    return os.getenv("FUNDER_ADDR")


def get_api_creds() -> ApiCreds | None:
    api_key = os.getenv("CLOB_API_KEY")
    secret = os.getenv("CLOB_SECRET")
    passphrase = os.getenv("CLOB_PASS_PHRASE")
    if api_key and secret and passphrase:
        return ApiCreds(
            api_key=api_key,
            api_secret=secret,
            api_passphrase=passphrase,
        )
    return None


def create_client(with_creds: bool = True) -> ClobClient:
    pk = get_private_key()
    funder = get_funder_address()

    kwargs = {
        "host": settings.CLOB_API_URL,
        "key": pk,
        "chain_id": settings.CHAIN_ID,
    }

    if funder:
        kwargs["signature_type"] = 1
        kwargs["funder"] = funder

    if with_creds:
        creds = get_api_creds()
        if creds:
            kwargs["creds"] = creds
        else:
            logger.warning("No API credentials found — run setup.py first")

    client = ClobClient(**kwargs)
    return client


def generate_api_credentials() -> ApiCreds:
    client = create_client(with_creds=False)
    creds = client.create_or_derive_api_creds()
    logger.info("API credentials generated successfully")
    logger.info(f"  CLOB_API_KEY={creds.api_key}")
    logger.info(f"  CLOB_SECRET={creds.api_secret}")
    logger.info(f"  CLOB_PASS_PHRASE={creds.api_passphrase}")
    logger.info("Add these to your config/.env file")
    return creds
