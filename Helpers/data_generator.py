"""Deterministic synthetic airline dataset; no real schedules or prices."""
import csv
import random
from pathlib import Path
from Helpers.config import DATA

AIRPORTS = [
    ("ORD", "Chicago", "source"), ("JFK", "New York", "source"),
    ("BOS", "Boston", "source"), ("ATL", "Atlanta", "hub"),
    ("DFW", "Dallas", "hub"), ("LAX", "Los Angeles", "destination"),
    ("SFO", "San Francisco", "destination"), ("SEA", "Seattle", "destination"),
]
FLIGHTS = [
    ("ORD","ATL",180,90,2,0.30), ("ORD","DFW",180,110,2.5,0.10),
    ("JFK","ATL",220,120,2.5,0.35), ("JFK","DFW",200,150,4,0.15),
    ("BOS","ATL",180,130,3,0.40), ("BOS","DFW",150,160,4,0.15),
    ("ATL","LAX",220,180,5,0.40), ("ATL","SFO",200,190,5,0.45),
    ("ATL","SEA",180,210,5.5,0.50), ("DFW","LAX",220,140,3,0.10),
    ("DFW","SFO",200,150,3.5,0.15), ("DFW","SEA",180,170,4,0.20),
]
DEMAND = [(s,d,n) for s, row in zip(("ORD","JFK","BOS"), ((120,80,60),(150,100,90),(80,70,50))) for d,n in zip(("LAX","SFO","SEA"),row)]


def write_csv(path, header, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def generate(directory: Path = DATA):
    directory.mkdir(parents=True, exist_ok=True)
    write_csv(directory / "airports.csv", ["airport","city","role"], AIRPORTS)
    write_csv(directory / "flights.csv", ["origin","destination","capacity","cost","hours","risk"], FLIGHTS)
    write_csv(directory / "demand.csv", ["origin","destination","passengers"], DEMAND)
    rng = random.Random(42)
    bookings, delays, costs = [], [], []
    for day in range(150):
        weekend = int(day % 7 >= 5)
        weather = rng.random()
        congestion = rng.random()
        fuel = rng.uniform(0.8,1.3)
        for s,d,n in DEMAND:
            bookings.append((day,s,d,n,weekend,max(0,round(n*(1+0.23*weekend)+rng.gauss(0,6)))))
        for s,d,cap,c,h,risk in FLIGHTS:
            p = min(.95, max(.02, risk*.7 + .25*weather + .18*congestion))
            delays.append((day,s,d,risk,weather,congestion,int(rng.random()<p)))
            costs.append((day,s,d,c,fuel,round(c*(.5+.5*fuel)+rng.gauss(0,3),2)))
    write_csv(directory/"historical_bookings.csv",["day","origin","destination","base","weekend","passengers"],bookings)
    write_csv(directory/"historical_delays.csv",["day","origin","destination","base_risk","weather","congestion","delayed"],delays)
    write_csv(directory/"historical_costs.csv",["day","origin","destination","base_cost","fuel_index","cost"],costs)


if __name__ == "__main__":
    generate()
