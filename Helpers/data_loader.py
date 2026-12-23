import pandas as pd
from Helpers.config import DATA


def load_inputs():
    return (pd.read_csv(DATA/"airports.csv"), pd.read_csv(DATA/"flights.csv"),
            pd.read_csv(DATA/"demand.csv"))
