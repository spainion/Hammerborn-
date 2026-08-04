#!/usr/bin/env python3
"""Expansion 19 - a market in every city that has a society to shop in it.

Four places have households, businesses and politics; three of them had nothing for sale,
including Siltmarket, whose entire identity is being a market and whose Licence Bench
argues about berth fees nobody could pay. The JSON API also never read the `markets` table
at all, so an LLM running the game through it could not price a filter in a market the
play console had always known about.
"""

import os
import sqlite3

DB = os.environ.get("WANDERING_AGE_DB") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wandering_age.db")
con = sqlite3.connect(DB)
con.execute("PRAGMA foreign_keys=ON")
con.executemany("INSERT OR REPLACE INTO markets VALUES(?,?,?,?,?)", [
    ("siltmarket", "rebreather_filter", "plentiful", 1.1,
     "Every third stall, and the Licence Bench takes a cut of each."),
    ("siltmarket", "meal", "plentiful", 0.8,
     "The Kettle Line will feed you for nothing; the stalls would rather you did not know."),
    ("siltmarket", "slug_round", "common", 1.0,
     "Sold openly. Berth fees are the thing worth fighting over here."),
    ("siltmarket", "berth_night", "common", 1.6,
     "Winter rates, and the Bench is arguing about raising them again."),
    ("siltmarket", "ashlands_chart", "scarce", 1.5,
     "Under a counter, from a woman who does not admit to drawing them."),
    ("the many mile", "rebreather_filter", "common", 1.2,
     "Family rigs sell to family rigs; a stranger pays the difference."),
    ("the many mile", "aether_cell", "scarce", 1.5,
     "Fuel is what the Fuel Moot is for. Nothing here is only a purchase."),
    ("the many mile", "meal", "plentiful", 0.9,
     "Eaten at somebody's tailgate, and you will be asked whose rig you came in on."),
    ("the many mile", "dust_crawler", "scarce", 1.3,
     "Sold with its history, whether you want it or not."),
    ("loomspire", "rebreather_filter", "common", 1.0,
     "Cable crews buy them by the crate; ask at the tower foot."),
    ("loomspire", "meal", "common", 1.0,
     "Communal kitchens. Payment is expected, and nobody will name a price."),
    ("loomspire", "revolver", "scarce", 1.4,
     "The Cable Court would rather you did not, and will not stop you."),
])
con.commit()
print("expansion 19 applied: a market wherever there is a society")
con.close()

con = sqlite3.connect(DB)
# Every item a market stocks must have a price, or a stall quotes a multiple of nothing.
# The singles come off the trade tables' bulk rates so the two never disagree: a case of
# twenty filters at 80 is 4 each, a crate of ten cells at 500 is 50.
con.executemany("INSERT OR REPLACE INTO prices VALUES(?,?)", [
    ("aether_cell", "50"), ("ashlands_chart", "50-200"), ("dust_crawler", "300-700"),
    ("skute", "120"), ("aether_skiff", "1400"),
])
# Four of the seven cities in motion belong to classes with no services at all, so a
# convoy, a seasonal market, an anchor town and a borer offered a traveller nothing.
con.executemany("INSERT OR REPLACE INTO city_services VALUES(?,?,?,?,?)", [
    ("convoy city", "berth", "wherever a family will have you", 0.7,
     "You are not renting space. You are being taken in, and it is remembered."),
    ("convoy city", "repair", "every rig its own, and every neighbour helping", 0.8,
     "Nothing is bought that can be owed instead."),
    ("convoy city", "medical", "a midwife and whoever has done it before", 1.1,
     "Good hands, no surgery, no anaesthetic worth the name."),
    ("convoy city", "law", "the Moot, weighted by stored fuel", 1.0,
     "A stranger has no weight in it at all."),
    ("seasonal market", "berth", "metered by the night, and rising", 1.6,
     "The Licence Bench sets it and the Bench is not shy."),
    ("seasonal market", "repair", "stallwrights; good, quick, and uninsured", 1.0,
     "Fine work on small things. Nothing structural."),
    ("seasonal market", "medical", "kitchen medicine, and a surgeon in season", 1.2,
     "Ask for the Kettle Line first. They will not charge you."),
    ("seasonal market", "law", "merchant court, contracts and seizures", 1.3,
     "Justice is available. It is priced."),
    ("anchor town", "berth", "tied to the tower, out of the wind", 0.9,
     "Assigned by the Cable Court, not sold."),
    ("anchor town", "repair", "cable-grade work, and slow", 1.1,
     "They will do it properly or refuse it."),
    ("anchor town", "medical", "a real infirmary, communally kept", 0.8,
     "Payment is a hand of labour if you have no Omega."),
    ("anchor town", "law", "open testimony, then a closed engineering vote", 1.0,
     "The deed you cannot show is the case you cannot win."),
    ("Borer-city", "berth", "sealed lock, and a wait", 1.4,
     "You come in on their pressure schedule or not at all."),
    ("Borer-city", "repair", "pressure-rated, and expensive", 1.5,
     "The only people who can weld something that will hold under ash."),
    ("Borer-city", "medical", "decompression and crush injury, nothing else", 1.3,
     "They are very good at the two things that happen down here."),
    ("Borer-city", "law", "the surfacing schedule is the law", 1.0,
     "Every dispute waits until they come up. Most stop mattering."),
])
con.commit()
print("expansion 19b applied: prices and services for every place that has a society")
con.close()
