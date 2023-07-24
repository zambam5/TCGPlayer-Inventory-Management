from flask import Flask
import inventory
import pandas as pd

"""
Short term goal:
Two upload spots and two buttons to choose the type

Long term goal:
Database for the current inventory"""

app = Flask(__name__)


@app.route("/")
def home():
    return "Hello World"
