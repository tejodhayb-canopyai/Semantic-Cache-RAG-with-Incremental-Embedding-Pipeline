#!/usr/bin/env python3
"""Quick test after clean re-ingest: Bob vs Jane on overpayment + general question."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from langchain_core.messages import HumanMessage
from cache_agent.orchestrator import build_orchestrator

def run(question: str, clearance: int, label: str):
    orch = build_orchestrator(cache=None)
    r = orch.invoke(
        {"messages": [HumanMessage(content=question)]},
        allowed_agents=["hr_agent", "tech_support_agent"],
        clearance_level=clearance,
    )
    ans = r["messages"][-1].content if r.get("messages") else ""
    print(f"\n--- {label} (clearance={clearance}) ---")
    print(f"Q: {question}")
    print(f"A: {ans[:400]}{'...' if len(ans) > 400 else ''}")
    return ans

def main():
    print("=== Post-ingest flow test ===\n")

    # Bob (2) - overpayment: should say not available
    a1 = run("What is the payroll overpayment procedure?", 2, "Bob (user)")
    assert "not available" in a1.lower() or "contact" in a1.lower(), f"Expected 'not available', got: {a1[:200]}"

    # Jane (3) - overpayment: should have actual procedure
    a2 = run("What is the payroll overpayment procedure?", 3, "Jane (hr_user)")
    assert "overpayment" in a2.lower() or "correct" in a2.lower() or "transaction" in a2.lower(), f"Expected procedure, got: {a2[:200]}"

    # Bob - general payroll (level 2): should get answer
    a3 = run("What is the policy for unclaimed payroll checks?", 2, "Bob - unclaimed checks")

    print("\n=== All tests passed ===")

if __name__ == "__main__":
    main()
