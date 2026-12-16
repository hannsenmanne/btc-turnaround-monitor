"""Expanding-window selection. Each test year's data is excluded from selection."""
from backtest import annual, datasets


def walk_forward(results, minimum=2):
    rows = []
    for i in range(minimum, len(results)):
        train = results.iloc[:i]
        test = results.iloc[i]
        winner = "candidate" if train.candidate.mean() > train.live.mean() else "live"
        rows.append((int(test.year), winner, test[winner], test.live, test.candidate))
    return rows


if __name__ == "__main__":
    for coin, prices, frame in datasets():
        results = annual(coin, prices, frame, start=2018)
        print(coin, "Testjahr | Auswahl | Mehr Coins ggü. DCA | Live | Kandidat")
        for year, winner, chosen, live, candidate in walk_forward(results):
            print(f"{year} {winner:10} {chosen:+.2%} {live:+.2%} {candidate:+.2%}")
