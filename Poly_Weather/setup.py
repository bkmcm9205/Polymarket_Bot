"""
One-time setup: generate API credentials and initialize database.
"""
import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from data.database import init_database
from core.auth import create_client, generate_api_credentials, get_api_creds


def main():
    print("=== Poly_Weather Setup ===\n")

    # 1. Initialize database
    print("1. Initializing database...")
    init_database()
    print("   Done.\n")

    # 2. Check API credentials
    print("2. Checking API credentials...")
    creds = get_api_creds()
    if creds:
        print("   API credentials found in .env")
    else:
        print("   No API credentials found.")
        print("   Generating new credentials via L1 EIP-712 signing...")
        try:
            creds = generate_api_credentials()
            print("\n   Add these to your config/.env file:")
            print(f"   CLOB_API_KEY={creds.api_key}")
            print(f"   CLOB_SECRET={creds.api_secret}")
            print(f"   CLOB_PASS_PHRASE={creds.api_passphrase}")
        except Exception as e:
            print(f"   Error generating credentials: {e}")
            print("   Make sure PK is set in config/.env")
            return

    # 3. Test connection
    print("\n3. Testing connection...")
    try:
        client = create_client(with_creds=True)
        from core.clob_client import TradingClient
        tc = TradingClient()
        balance = tc.get_usdc_balance()
        print(f"   Connected! USDC balance: ${balance:.2f}")
    except Exception as e:
        print(f"   Connection failed: {e}")
        print("   Check your .env credentials")
        return

    # 4. Test market discovery
    print("\n4. Testing market discovery...")
    try:
        from core.gamma_client import GammaClient
        gamma = GammaClient()
        markets = gamma.get_active_markets(limit=5, tag="weather")
        print(f"   Found {len(markets)} weather markets")
        for m in markets[:3]:
            parsed = gamma.parse_market(m)
            print(f"   - {parsed['question'][:60]}... (YES={parsed['yes_price']})")
    except Exception as e:
        print(f"   Market discovery failed: {e}")

    print("\n=== Setup complete! ===")
    print("Run 'python main.py' to start the bot (simulation mode by default)")


if __name__ == "__main__":
    main()
