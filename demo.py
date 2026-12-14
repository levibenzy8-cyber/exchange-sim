"""See the order book work, step by step, in a colored terminal view.

    python demo.py          runs the demo step by step
    python demo.py --fast   no pauses between steps

Needs the `rich` library for colors:  pip install rich
"""
import sys
import time

from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from engine.order import Side
from engine.order_book import OrderBook

BUY, SELL = Side.BUY, Side.SELL
console = Console()
PAUSE = 0 if "--fast" in sys.argv else 1.2


def dollars(cents):
    return f"${cents / 100:,.2f}"


def ladder(book, title):
    """The order book as a ladder: asks (red) on top, bids (green) below."""
    table = Table(box=None, show_header=True, header_style="bold dim", pad_edge=False)
    table.add_column("Bid qty", justify="right", style="green", width=8)
    table.add_column("Price", justify="center", width=16)
    table.add_column("Ask qty", justify="left", style="red", width=8)
    table.add_column("Queue (oldest first)", style="dim", width=22)

    for price, queue in sorted(book.asks.items(), reverse=True):
        qty = sum(o.qty for o in queue)
        table.add_row("", Text(dollars(price), style="bold red"), str(qty),
                      " → ".join(f"#{o.order_id}:{o.qty}" for o in queue))

    bb, ba = book.best_bid(), book.best_ask()
    spread = dollars(ba - bb) if bb is not None and ba is not None else "n/a"
    table.add_row("", Text(f"── {spread} ──", style="yellow"), "", "")

    for price, queue in sorted(book.bids.items(), reverse=True):
        qty = sum(o.qty for o in queue)
        table.add_row(str(qty), Text(dollars(price), style="bold green"), "",
                      " → ".join(f"#{o.order_id}:{o.qty}" for o in queue))

    return Panel(table, title=f"[bold]{title}[/]", border_style="blue", expand=False)


def event(book, who, text, trades, note=""):
    side_color = "green" if "BUY" in text else "red"
    lines = [Text.assemble((f"{who}: ", "bold"), (text, side_color))]
    if trades:
        for t in trades:
            lines.append(Text(f"  ⚡ TRADE {t.qty} @ {dollars(t.price)}   "
                              f"buyer #{t.buy_order_id} ← seller #{t.sell_order_id}",
                              style="bold yellow"))
    else:
        lines.append(Text("  no trade, order rests in the book", style="dim"))
    if note:
        lines.append(Text(f"  {note}", style="italic cyan"))
    console.print(Group(*lines))
    console.print(ladder(book, "Order book"))
    time.sleep(PAUSE)


def main():
    book = OrderBook()
    console.rule("[bold blue]exchange-sim[/]  ·  matching engine demo")

    event(book, "Alice", "SELL 10 @ $101.00", book.add_limit_order(1, SELL, 10100, 10))
    event(book, "Bob", "SELL 5 @ $102.00", book.add_limit_order(2, SELL, 10200, 5))
    event(book, "Cara", "SELL 4 @ $101.00", book.add_limit_order(3, SELL, 10100, 4),
          "same price as Alice, but she arrived later, so she queues behind her")
    event(book, "Dan", "BUY 8 @ $99.00", book.add_limit_order(4, BUY, 9900, 8))
    event(book, "Eve", "BUY 6 @ $100.00", book.add_limit_order(5, BUY, 10000, 6))
    event(book, "Frank", "BUY 12 @ $101.00  (crosses the spread)",
          book.add_limit_order(6, BUY, 10100, 12),
          "same price, so the earlier order goes first: all 10 of Alice's, then 2 of Cara's")
    event(book, "Gina", "market SELL 9 (any price)", book.add_market_order(7, SELL, 9),
          "hits the highest bid first: all 6 of Eve's @ $100, then 3 of Dan's @ $99")

    ok = book.cancel(2)
    console.print(Text.assemble(("Bob: ", "bold"), (f"cancel #2 → {ok}", "magenta")))
    console.print(ladder(book, "Final book"))


if __name__ == "__main__":
    main()
