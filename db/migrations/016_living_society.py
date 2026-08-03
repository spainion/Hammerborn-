#!/usr/bin/env python3
"""Expansion 16 - ownership, households, civic politics, and autonomous world motion."""

import os
import sqlite3

DB = os.environ.get("WANDERING_AGE_DB") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "wandering_age.db")
con = sqlite3.connect(DB)
con.execute("PRAGMA foreign_keys=ON")
con.executescript("""
CREATE TABLE IF NOT EXISTS properties(
  id TEXT PRIMARY KEY, place TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL,
  owner_type TEXT NOT NULL, owner_id TEXT NOT NULL, occupants TEXT NOT NULL,
  value_omega INTEGER NOT NULL CHECK(value_omega>=0), condition TEXT NOT NULL,
  claim_basis TEXT NOT NULL, income TEXT NOT NULL, note TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS households(
  id TEXT PRIMARY KEY, culture TEXT NOT NULL, place TEXT NOT NULL, surname TEXT NOT NULL,
  adults INTEGER NOT NULL CHECK(adults>=0), children INTEGER NOT NULL CHECK(children>=0),
  dependents INTEGER NOT NULL CHECK(dependents>=0), livelihood TEXT NOT NULL,
  pressure INTEGER NOT NULL CHECK(pressure BETWEEN 0 AND 100), secret TEXT NOT NULL,
  outlook TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS businesses(
  id TEXT PRIMARY KEY, place TEXT NOT NULL, district TEXT NOT NULL, name TEXT NOT NULL,
  kind TEXT NOT NULL, owner TEXT NOT NULL, staff INTEGER NOT NULL CHECK(staff>=0),
  stock TEXT NOT NULL, price_mod REAL NOT NULL, politics TEXT NOT NULL, note TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS political_bodies(
  id TEXT PRIMARY KEY, place TEXT NOT NULL, name TEXT NOT NULL, body_type TEXT NOT NULL,
  faction TEXT, seats INTEGER NOT NULL CHECK(seats>=0),
  legitimacy INTEGER NOT NULL CHECK(legitimacy BETWEEN 0 AND 100), agenda TEXT NOT NULL,
  opposition TEXT NOT NULL, method TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS social_groups(
  id TEXT PRIMARY KEY, parent_group TEXT, culture TEXT NOT NULL, place TEXT NOT NULL,
  name TEXT NOT NULL, kind TEXT NOT NULL, members INTEGER NOT NULL CHECK(members>=0),
  belief TEXT NOT NULL, practice TEXT NOT NULL, tension TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS npc_development(
  npc TEXT PRIMARY KEY REFERENCES npcs(id), age INTEGER NOT NULL CHECK(age>=0),
  family TEXT NOT NULL, education TEXT NOT NULL, aspiration TEXT NOT NULL,
  belief TEXT NOT NULL, fear TEXT NOT NULL, autonomy TEXT NOT NULL,
  insight TEXT NOT NULL, last_change_day INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS world_pulses(
  id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER NOT NULL, place TEXT NOT NULL,
  domain TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
  consequence TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_property_owner ON properties(owner_type,owner_id);
CREATE INDEX IF NOT EXISTS idx_world_pulses_day ON world_pulses(day,place);
""")

con.executemany("INSERT OR REPLACE INTO taxonomy VALUES(?,?,?,?,?,?)", [
 ("locomotion","caravan","Caravan","A settlement distributed across linked independent rigs; it can scatter and reform.","The Many Mile","Hard to besiege, hard to govern."),
 ("locomotion","raft","Ash Raft","Broad low-pressure sleds poled and winched across compacted ash.","Siltmarket","Seasonal routes vanish after storms."),
 ("locomotion","cable","Cable Crawler","A settlement hauling itself between inherited anchor towers.","Loomspire","Its route is fixed by surviving towers."),
])
con.executemany("INSERT OR REPLACE INTO cities VALUES(?,?,?,?,?,?,?,?,?)", [
 (55,"The Many Mile","caravan","convoy city","8,400","18 km/h","cinderkin","living","Forty-seven family rigs vote by fuel share; any rig may leave at dawn."),
 (56,"Siltmarket","raft","seasonal market","3,100","6 km/h","guilds","living","A flat ash-sled bazaar that follows the hard crust and beaches for winter."),
 (57,"Loomspire","cable","anchor town","5,700","4 km/h","rooted","living","Hauls itself between six pre-Sundering towers whose ownership decides its law."),
])
con.executemany("INSERT OR REPLACE INTO city_state VALUES(?,?,?,?,?,?,?,?)", [
 ("The Many Mile","ashflats","east by scattered family vote",18,28,"fuel and marriages","6 days to Gutterlight","Its lead rig changes weekly."),
 ("Siltmarket","stillfields","north along hardened ash",6,41,"water and stall fees","seasonal","Soft ground can strand the whole market."),
 ("Loomspire","scar","toward Anchor Four",4,19,"cable grease and grain","11 days to Anchor Four","One severed cable can change an election."),
])
con.executemany("INSERT OR REPLACE INTO properties VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", [
 ("prop_vell_shop","Gutterlight","shop","Vell's Brass Measure","person","vell","Vell; two apprentices",480,"serviceable","registered purchase","gauge repair and discreet diagnostics","The back room is better secured than the till."),
 ("prop_mile_rig17","The Many Mile","family rig","Seventeenth Hearth","household","hh_sorn","Sorn household; three hired hands",2100,"worn","inheritance and fuel share","haulage vote and condenser rent","Leaving the convoy would erase two families' water access."),
 ("prop_loom_anchor4","Loomspire","infrastructure","Anchor Four","group","loom_cable_court","rotating maintenance crews",12000,"strained","ancestral tower deed","route tolls","Its deed is older than the city and disputed by six households."),
 ("prop_silt_stall9","Siltmarket","market stall","Nine Kettles","person","mara_quill","Mara; partner; one child",190,"patched","seasonal licence","food and boiled filter cloth","The stall feeds debtors even when they cannot pay."),
])
con.executemany("INSERT OR REPLACE INTO households VALUES(?,?,?,?,?,?,?,?,?,?,?)", [
 ("hh_sorn","cinderkin","The Many Mile","Sorn",3,4,1,"condenser hauling",38,"One adult sold the same fuel share twice.","Children learn rig coupling before letters and expect to vote at sixteen."),
 ("hh_quill","guildborn","Siltmarket","Quill",2,1,2,"prepared food and laundry",57,"They hide an unlicensed chartist.","Security means a stocked kettle and no Guild inspector."),
 ("hh_aran","rooted","Loomspire","Aran",4,3,0,"cable inspection",22,"Their tower deed is a careful forgery.","Education is communal; ownership is stewardship until challenged."),
 ("hh_drail","scavenger","Gutterlight","Drail",1,2,1,"wreck sorting",73,"The eldest child found a live aether cell and told nobody.","Tomorrow is a practical problem, not a promise."),
])
con.executemany("INSERT OR REPLACE INTO businesses VALUES(?,?,?,?,?,?,?,?,?,?,?)", [
 ("biz_brass_measure","Gutterlight","Lower Gantry","The Brass Measure","instrument repair","vell",3,"gauges; seals; quiet advice",1.15,"neutral in public, information broker in practice","Refuses unsafe pressure work regardless of payment."),
 ("biz_nine_kettles","Siltmarket","Food Line","Nine Kettles","cookshop","mara_quill",4,"stew; boiled cloth; clean water",0.9,"feeds strikers on credit","Children eat before armed customers."),
 ("biz_mile_coupling","The Many Mile","Rig Seventeen","Sorn Coupling","haulage and coupling","hh_sorn",6,"pins; tow cable; condenser time",1.05,"fuel-share conservative","A broken promise can split the convoy."),
 ("biz_anchor_grease","Loomspire","Anchor Four","The Black Hand","cable service","loom_cable_court",11,"grease; wire; climbing harness",1.2,"Rooted cooperative","Its books expose who truly pays for the city to move."),
])
con.execute("""INSERT OR REPLACE INTO npcs(id,name,status,loc,disposition,ghost,note,loc_detail)
               VALUES('mara_quill','Mara Quill','alive','Siltmarket','guarded',0,
               'Cookshop owner, parent, creditor to hungry people, and unwilling political organiser.',
               'Nine Kettles on the Food Line')""")
con.execute("""INSERT OR REPLACE INTO npc_voice VALUES(
  'mara_quill','v_guild',
  'Counts bowls, children, exits and debts before answering a question.',
  'A permanent berth, a fed household, and the hidden chartist kept alive.',
  'That feeding the strike was a deliberate political choice.',
  'Offers food before trust; becomes exact and unsentimental when anyone threatens a child.')""")
con.executemany("INSERT OR REPLACE INTO political_bodies VALUES(?,?,?,?,?,?,?,?,?,?)", [
 ("mile_fuel_moot","The Many Mile","Fuel Moot","weighted assembly","cinderkin",47,61,"keep every family rig free to depart","water-share families","public tally weighted by stored fuel"),
 ("silt_licence_bench","Siltmarket","Licence Bench","merchant court","guilds",9,44,"raise winter berth fees","stallholders and porters","contracts, seizures, and selective forgiveness"),
 ("loom_cable_court","Loomspire","Cable Court","maintenance council","rooted",12,72,"repair Anchor Four before the next haul","deed claimants","open testimony followed by closed engineering vote"),
 ("gutter_shift_council","Gutterlight","Shift Council","labour council",None,18,53,"shorten bellows shifts after three deaths","furnace factors","slowdowns, mutual aid, and named witnesses"),
])
con.executemany("INSERT OR REPLACE INTO social_groups VALUES(?,?,?,?,?,?,?,?,?,?)", [
 ("mile_uncoupled",None,"cinderkin","The Many Mile","The Uncoupled","youth movement",83,"a rig that cannot leave is property, not family","detach one rig for a night each new moon","elders call the practice wasteful and dangerous"),
 ("silt_kettle_line",None,"mixed","Siltmarket","Kettle Line","mutual aid",126,"hunger voids obedience before it voids contracts","one meal without questions","the Licence Bench calls it concealed wages"),
 ("loom_deedless","loom_cable_court","rooted","Loomspire","The Deedless","reform caucus",39,"maintenance labour creates a claim equal to inheritance","publish repair hours on the tower","six old families threaten to uncouple their votes"),
 ("gutter_small_hands","gutter_shift_council","scavenger","Gutterlight","Small Hands School","learning circle",31,"children who can read gauges need not enter hot ducts","two hours of letters after sorting shift","foremen want the children back on piecework"),
])
con.executemany("INSERT OR REPLACE INTO npc_development VALUES(?,?,?,?,?,?,?,?,?,?)", [
 ("vell",34,"estranged sister in a Guild convoy","instrument maker; forbidden aetherics notes","own a workshop nobody can confiscate","competence creates obligation","being registered as a technomancer","chooses clients by survivability, not wealth","Has begun separating what machines reveal from what frightened people project onto them.",1),
 ("mara_quill",29,"partner and one child","market arithmetic; kitchen medicine","buy a permanent berth","nobody should bargain while hungry","Guild discovery of the hidden chartist","extends credit, remembers every cruelty","Understands that private charity has already made her a public opponent.",1),
])
con.commit()
print("expansion 16 applied: living society and ownership")
con.close()
