#!/usr/bin/env python3
"""Test L1 cache respects clearance_level: Bob then Jane, same question, different answers."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from api.chat_service import ask

# Mock users
Bob = type("User", (), {"role": "user"})()
Jane = type("User", (), {"role": "hr_user"})()

QUESTION = "What is the payroll overpayment procedure?"

def main():
    print("=== L1 cache + clearance test ===\n")

    print("1. Bob (user, clearance=2) asks...")
    ans_bob, from_cache_bob, _, _, _, _, _ = ask(QUESTION, Bob)
    print(f"   from_cache: {from_cache_bob}")
    print(f"   Answer: {ans_bob[:200]}...")
    assert "not available" in ans_bob.lower() or "contact" in ans_bob.lower(), f"Bob should get 'not available', got: {ans_bob[:150]}"

    print("\n2. Jane (hr_user, clearance=3) asks same question...")
    ans_jane, from_cache_jane, _, _, _, _, _ = ask(QUESTION, Jane)
    print(f"   from_cache: {from_cache_jane}")
    print(f"   Answer: {ans_jane[:200]}...")
    # Jane must get the actual procedure (Overpayments Table, ANA, etc.), not "not available"
    has_procedure = any(
        kw in ans_jane.lower() for kw in ["overpayments table", "ana", "transaction", "correct payroll"]
    )
    assert has_procedure, (
        f"Jane should get actual procedure (Overpayments Table, ANA, etc.), got: {ans_jane[:200]}"
    )

    print("\n=== Cache clearance test PASSED ===")

if __name__ == "__main__":
    main()
