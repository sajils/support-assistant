from app.approvals import decide, list_pending


def main():
    reviewer = input("Your name (reviewer): ").strip() or "reviewer"

    while True:
        pending = list_pending()
        print(f"\n{len(pending)} refund request(s) pending:")

        # Unpack each row into named variables and print them
        for request_id, customer_id, order_number, amount_pence, reason, created_at in pending:
            print(f"  #{request_id}  {customer_id}  {order_number}  £{amount_pence / 100:.2f}  "
                  f"{reason}  ({created_at:%Y-%m-%d %H:%M})")

        command = input("\nType 'a 3' to approve #3, 'r 3' to reject, or 'q' to quit: ").strip().lower()
        if command == "q":
            break

        # "a 3" → action "a", id "3"
        parts = command.split()
        if len(parts) != 2 or parts[0] not in {"a", "r"} or not parts[1].isdigit():
            print("Please type, for example, 'a 3' or 'r 3'.")
            continue

        approved = parts[0] == "a"
        if decide(int(parts[1]), approved, reviewer):
            print(f"Request #{parts[1]} {'approved' if approved else 'rejected'} by {reviewer}.")
        else:
            print("That request isn't pending (already decided, or doesn't exist).")


if __name__ == "__main__":
    main()