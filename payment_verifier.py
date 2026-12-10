"""On-chain Ethereum (Mainnet + Sepolia) and PayPal REST verification helpers."""

from __future__ import annotations

import os
from typing import Any

import requests

ETH_RPC_ENDPOINTS: dict[str, list[str]] = {
    "Ethereum Mainnet": [
        "https://ethereum-rpc.publicnode.com",
        "https://eth.llamarpc.com",
    ],
    "Sepolia Testnet (Free Demo ETH)": [
        "https://ethereum-sepolia-rpc.publicnode.com",
        "https://rpc.sepolia.org",
    ],
}

REQUEST_TIMEOUT = 10


def get_allowed_eth_networks() -> list[str]:
    """Return Mainnet only by default so free testnet transactions cannot unlock Pro in production.

    Set ALLOW_ETH_TESTNET=true in private .env or Streamlit Secrets only during a live demo.
    """
    allow_testnet = os.getenv("ALLOW_ETH_TESTNET", "").strip().lower() in {"1", "true", "yes"}
    if allow_testnet:
        return list(ETH_RPC_ENDPOINTS.keys())
    return ["Ethereum Mainnet"]


def _rpc_call(rpc_urls: list[str], method: str, params: list[Any]) -> Any:
    """Call a JSON-RPC method across backup public Ethereum nodes."""
    last_err: Exception | None = None
    for url in rpc_urls:
        try:
            resp = requests.post(
                url,
                json={"jsonrpc": "2.0", "method": method, "params": params, "id": 1},
                headers={"Content-Type": "application/json"},
                timeout=REQUEST_TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json()
            if "error" in data and data["error"]:
                raise ValueError(data["error"].get("message", "RPC error"))
            return data.get("result")
        except Exception as exc:
            last_err = exc
            continue
    raise RuntimeError(f"Could not reach Ethereum RPC node ({last_err})")


def verify_ethereum_payment(
    tx_hash: str,
    merchant_address: str,
    required_eth: float,
    network: str = "Ethereum Mainnet",
) -> tuple[bool, str, dict[str, Any]]:
    """Verify an Ethereum transaction hash on-chain before unlocking Pro access.

    Checks:
    1. Valid 66-char 0x transaction hash format
    2. Transaction mined & receipt status == 0x1 (success)
    3. Recipient (`to`) matches MERCHANT_ETH_ADDRESS
    4. Sent amount >= required_eth * 0.90 (10% slippage tolerance)
    """
    cleaned_hash = tx_hash.strip()
    if not cleaned_hash.startswith("0x") or len(cleaned_hash) != 66:
        return (
            False,
            "Please paste a full 66-character Ethereum Transaction Hash (`0x...`), not just a wallet address.",
            {},
        )

    try:
        int(cleaned_hash[2:], 16)
    except ValueError:
        return False, "Invalid hexadecimal characters in transaction hash.", {}

    if network not in get_allowed_eth_networks():
        return False, "Only Ethereum Mainnet payments are accepted.", {}

    rpc_urls = ETH_RPC_ENDPOINTS.get(network, ETH_RPC_ENDPOINTS["Ethereum Mainnet"])

    try:
        tx = _rpc_call(rpc_urls, "eth_getTransactionByHash", [cleaned_hash])
        if not tx:
            return (
                False,
                f"Transaction not found yet on {network}. Wait ~15 seconds after sending and try again.",
                {},
            )

        receipt = _rpc_call(rpc_urls, "eth_getTransactionReceipt", [cleaned_hash])
        if not receipt:
            return (
                False,
                f"Transaction is still pending confirmation on {network}. Wait a few seconds and verify again.",
                {},
            )

        if receipt.get("status") != "0x1":
            return False, "This transaction failed or reverted on-chain (`status != 0x1`).", {}

        to_addr = (tx.get("to") or "").strip().lower()
        if to_addr != merchant_address.strip().lower():
            return (
                False,
                f"Recipient mismatch: transaction was sent to `{tx.get('to')}`, not `{merchant_address}`.",
                {},
            )

        value_wei = int(tx.get("value", "0x0"), 16)
        value_eth = value_wei / 1e18
        min_eth = required_eth * 0.90
        if value_eth < min_eth:
            return (
                False,
                f"Amount too low: transaction sent `{value_eth:.5f} ETH`, but at least `{min_eth:.5f} ETH` (~$9.99) is required.",
                {},
            )

        return (
            True,
            f"Verified on {network}! Received {value_eth:.5f} ETH.",
            {"tx_hash": cleaned_hash, "value_eth": value_eth, "network": network},
        )
    except Exception as exc:
        return False, f"Verification check failed: {exc}", {}


def paypal_api_configured() -> bool:
    """Return True if PAYPAL_CLIENT_ID and PAYPAL_SECRET are present in environment."""
    return bool(os.getenv("PAYPAL_CLIENT_ID", "").strip() and os.getenv("PAYPAL_SECRET", "").strip())


def _paypal_base_url() -> str:
    """Return Sandbox or Live PayPal API base URL based on PAYPAL_ENV."""
    env = os.getenv("PAYPAL_ENV", "sandbox").strip().lower()
    return "https://api-m.paypal.com" if env == "live" else "https://api-m.sandbox.paypal.com"


def _get_paypal_token() -> str:
    """Fetch an OAuth2 bearer token from PayPal."""
    cid = os.getenv("PAYPAL_CLIENT_ID", "").strip()
    secret = os.getenv("PAYPAL_SECRET", "").strip()
    resp = requests.post(
        f"{_paypal_base_url()}/v1/oauth2/token",
        auth=(cid, secret),
        data={"grant_type": "client_credentials"},
        timeout=REQUEST_TIMEOUT,
    )
    resp.raise_for_status()
    return str(resp.json()["access_token"])


def create_paypal_order(amount_usd: str = "9.99") -> tuple[bool, str, str]:
    """Create a PayPal Checkout order and return (ok, order_id_or_error, approve_url)."""
    try:
        token = _get_paypal_token()
        resp = requests.post(
            f"{_paypal_base_url()}/v2/checkout/orders",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json={
                "intent": "CAPTURE",
                "purchase_units": [
                    {
                        "description": "Crypto Watcher Pro (1 Month)",
                        "amount": {"currency_code": "USD", "value": amount_usd},
                    }
                ],
            },
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        order_id = str(data["id"])
        approve_url = ""
        for link in data.get("links", []):
            if link.get("rel") == "approve":
                approve_url = str(link.get("href", ""))
                break
        return True, order_id, approve_url
    except Exception as exc:
        return False, f"PayPal order creation failed: {exc}", ""


def capture_paypal_order(order_id: str) -> tuple[bool, str]:
    """Capture and verify a PayPal order status == COMPLETED."""
    try:
        token = _get_paypal_token()
        resp = requests.post(
            f"{_paypal_base_url()}/v2/checkout/orders/{order_id.strip()}/capture",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            timeout=REQUEST_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        status = str(data.get("status", ""))
        if status == "COMPLETED":
            return True, f"PayPal order {order_id} verified (COMPLETED)!"
        return False, f"PayPal order status is `{status}` (not COMPLETED yet)."
    except Exception as exc:
        return False, f"PayPal capture failed: {exc}"
