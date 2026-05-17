"""
setup_database.py — Creates reviews.db with ~900 reviews across 15 issue types.

Avg rating target: ~3.9
Distribution is designed so the pie chart shows ~15 sectors with a realistic
mix — some large (Friendly Staff ~19%), some medium, some small — never tiny
slivers. Each issue type has 15-20 distinct review templates; the script
cycles through them with randomized branch / source / date / reviewer metadata
to hit the target count per issue.
"""
import sqlite3, random
from datetime import datetime, timedelta

DB_PATH = "reviews.db"
BRANCHES = ["New York Inn", "Miami Qualis", "Atlanta Express", "SFO Residency"]
SOURCES = ["Google", "Yelp", "TripAdvisor"]


# ════════════════════════════════════════════════════════════════════════════
#  REVIEW TEMPLATES — grouped by intended issue type
#  Format: (text, rating, max_likes)
# ════════════════════════════════════════════════════════════════════════════

TEMPLATES = {

    # ───────────────────── POSITIVE THEMES (665 reviews total) ─────────────

    "Friendly Staff": [
        ("Staff were incredibly friendly from arrival to departure. Genuinely warm welcomes every single time.", 5, 6),
        ("Front desk team was wonderful — patient, helpful, and made us feel like regulars from day one.", 5, 4),
        ("Concierge went above and beyond. Booked dinners, called ahead for our anniversary, gave us insider tips.", 5, 8),
        ("Bellhop helped with every bag and walked us through the amenities. Great onboarding experience.", 5, 3),
        ("Manager came over personally to greet us. Felt like staying with friends rather than checking into a hotel.", 5, 5),
        ("Housekeeping was so polite every day. Always greeted us in the hallway with a smile.", 4, 2),
        ("Reception staff handled our crazy schedule changes without batting an eye. True professionals.", 5, 3),
        ("The whole team genuinely seemed happy to be there. That energy makes a real difference.", 5, 4),
        ("Doorman knew our names by the second day. Small thing but it really matters.", 5, 5),
        ("Loved how the staff treated our kids — so patient and kind with their endless questions.", 5, 6),
        ("Restaurant servers were attentive without hovering. They hit the perfect balance.", 4, 2),
        ("Staff remembered our anniversary and surprised us with a card and dessert. So thoughtful.", 5, 9),
        ("Wonderful crew — every interaction was polite, efficient, and warm.", 4, 3),
        ("Felt welcomed from the moment we walked in. Sets the tone for the entire stay.", 5, 2),
        ("Best hotel staff I've encountered in years. Professional but never robotic.", 5, 4),
        ("Genuinely friendly people working here. Made the trip memorable.", 5, 3),
        ("Front desk lady gave us a handwritten note with restaurant recs. Loved that touch.", 5, 7),
        ("Valet team was outstanding — quick, friendly, and remembered our car.", 4, 2),
        ("Even the maintenance guy who fixed our shower was warm and apologetic about the delay.", 4, 3),
        ("Genuinely kind people from check-in to checkout. You can tell management hires for personality.", 5, 5),
    ],

    "Excellent Room": [
        ("Room was absolutely beautiful — spotless, modern, with little touches that made it feel premium.", 5, 7),
        ("Loved the spacious suite. Plenty of room for the family and the bathroom was incredible.", 5, 5),
        ("King bed was the best I've slept on in any hotel. Like floating on a cloud.", 5, 6),
        ("Rooms were immaculate. Fresh linens, marble bathroom, everything pristine.", 5, 4),
        ("The renovated rooms are worth every dollar. Modern finishes and great water pressure.", 4, 3),
        ("Floor-to-ceiling windows with an amazing view. Loved waking up to it every morning.", 5, 8),
        ("Room had everything we needed — fast WiFi, good desk, comfortable bed, quiet AC.", 4, 2),
        ("The bathroom alone was worth the trip. Rainfall shower, heated floors, double vanity.", 5, 6),
        ("Loved the smart room controls. Lighting, curtains, temperature — all from a tablet.", 4, 3),
        ("Spotless every day. Housekeeping is clearly excellent at their job.", 4, 2),
        ("The corner suite had wrap-around windows. Spectacular at sunset and sunrise.", 5, 7),
        ("Room exceeded the photos on the website. Often it's the opposite — refreshing change.", 5, 4),
        ("Pillow menu, premium toiletries, plush robes — they thought of everything.", 5, 3),
        ("Genuinely the most comfortable hotel room we've ever had. Sleep was incredible.", 5, 5),
        ("Beautiful space — well-designed, well-maintained, and quiet. Loved it.", 4, 2),
        ("Room had a workspace setup that put my home office to shame. Loved working from here.", 4, 3),
        ("Suite with separate living area and a soaking tub. Felt more like an apartment.", 5, 4),
        ("Rooms freshly renovated and it shows — no scuffs, no dated fixtures. Quality.", 4, 2),
        ("Bathroom was the highlight. Heated floors, rainfall shower, marble everywhere. Spa-like.", 5, 6),
        ("Loved the blackout curtains and the room temperature controls. Perfect sleeping setup.", 5, 3),
    ],

    "Perfect Location": [
        ("Location was perfect — walking distance to everything we wanted to see.", 5, 5),
        ("Right in the middle of the action. Restaurants, shops, subway all within a block.", 5, 4),
        ("Couldn't ask for a better spot. Heart of the city but quiet at night.", 5, 6),
        ("Walking distance to the conference venue saved us so much money on transport.", 4, 3),
        ("Easy walk to the main attractions. We didn't take a cab once during our stay.", 5, 4),
        ("The neighborhood was charming — cafes, parks, and a farmers market right outside.", 5, 5),
        ("Steps from the subway and major sights. Couldn't have picked a better base.", 5, 3),
        ("The location made the trip. Everything we wanted to do was nearby.", 4, 2),
        ("Right on the waterfront with stunning views. Fell asleep to the sound of waves.", 5, 7),
        ("Best part is how close it is to everything. We walked everywhere.", 4, 2),
        ("Loved being so central. Saved hours each day not commuting to attractions.", 5, 4),
        ("Great neighborhood for exploring on foot. Lots of local restaurants worth trying.", 4, 3),
        ("Beautiful tree-lined street with the city's best attractions a short walk away.", 5, 5),
        ("Quiet residential block but five minutes from the busy district. Best of both worlds.", 5, 4),
        ("Five-minute walk to the train station, ten to the main square. Ideal placement.", 4, 2),
        ("Perfect for sightseeing on foot. Everything is within a 15-minute radius.", 5, 3),
        ("Wonderful location — walked to dinner each night and discovered great spots.", 4, 4),
        ("Across the street from the park, two blocks from museums. Couldn't be better.", 5, 5),
        ("Loved being able to walk to the beach in five minutes every morning.", 5, 6),
        ("Central without the chaos. Quiet street but everything is right there.", 5, 3),
    ],

    "Great Breakfast": [
        ("Breakfast buffet was incredible — fresh pastries, made-to-order omelettes, great coffee.", 5, 6),
        ("Best hotel breakfast I've had in years. Real food, well-prepared, plenty of options.", 5, 5),
        ("The breakfast spread had something for everyone. Kids loved it, we loved it.", 4, 3),
        ("Fresh fruit, hot dishes, excellent coffee. Sets you up for the day perfectly.", 5, 4),
        ("The chef came out and asked about preferences. That's next-level breakfast service.", 5, 7),
        ("Loved the made-to-order pancakes. Hot, fluffy, served with real maple syrup.", 5, 4),
        ("Breakfast was a highlight. Quality ingredients and a beautiful presentation.", 4, 2),
        ("Best hotel coffee I've had. They take it seriously and it shows.", 5, 3),
        ("Breakfast included gluten-free and vegan options without us asking. Inclusive and thoughtful.", 5, 6),
        ("Generous breakfast that didn't feel rushed. We lingered with the coffee every morning.", 4, 3),
        ("Eggs Benedict made to order, fresh juice, real bacon. Breakfast done right.", 5, 5),
        ("The breakfast room had beautiful views and the food was as good as the scenery.", 5, 6),
        ("Loved that breakfast started at 6am. As an early traveler this saved me.", 4, 2),
        ("Pastries clearly baked that morning. The croissants were as good as Paris.", 5, 4),
        ("Breakfast was buffet plus made-to-order — best of both. And the bacon was crispy.", 4, 3),
        ("Generous spread of local breakfast specialties. Loved trying new things daily.", 5, 5),
    ],

    "Quiet Room": [
        ("Incredibly quiet room despite being downtown. Great soundproofing. Slept like a baby.", 5, 4),
        ("Loved how peaceful the room was. No street noise, no neighbor noise — blissful silence.", 5, 3),
        ("Room was on the back side away from the road and completely silent. Heavenly.", 5, 5),
        ("Best sleep I've had in months. Soundproofing in this hotel is top-tier.", 5, 4),
        ("Quiet, dark, perfectly climate-controlled. Exactly what a tired traveler needs.", 4, 2),
        ("Despite being on a busy street the room was incredibly quiet. Great windows.", 4, 3),
        ("Slept undisturbed all night. Loved the white-noise option on the AC too.", 5, 5),
        ("Genuinely silent room. You'd never know we were in the middle of a major city.", 5, 4),
        ("Best soundproofing I've experienced in any hotel. Heaven for light sleepers.", 5, 6),
        ("Perfect sleeping environment — cool, dark, completely quiet.", 4, 2),
        ("Soundproofing was so good my partner could watch TV while I slept. Marriage saver.", 5, 7),
        ("Could not hear a single thing from the hallway or neighboring rooms. Bliss.", 5, 3),
    ],

    # ───────────────────── NEGATIVE THEMES (235 reviews total) ─────────────

    "Dirty Room": [
        ("Room was filthy when we arrived. Hair on the sheets, stains on the carpet, sticky surfaces.", 1, 12),
        ("Bathroom had mold in the grout and the shower was clogged. Disgusting.", 1, 10),
        ("Housekeeping skipped our room. Trash overflowing, towels piled up, bed not made.", 2, 6),
        ("Found dried food on the desk, dust everywhere, and a hair on the pillow. Gross.", 1, 14),
        ("Carpet looked like it hadn't been cleaned in years. Stains, smells, discoloration.", 2, 8),
        ("TV remote was sticky, phone had grime on it, surfaces felt unwashed.", 2, 5),
        ("Cockroaches in the bathroom. We requested another room and they downgraded us.", 1, 18),
        ("Towels smelled musty. Sheets had visible stains. Slept in our clothes.", 1, 11),
        ("Mildew on the shower curtain, mold on the ceiling. How is this acceptable?", 1, 9),
        ("Room was clearly not deep-cleaned between guests. Wrappers under the bed.", 2, 7),
        ("Dirty dishes from previous guests still in the kitchenette. Unacceptable.", 1, 13),
        ("Bedding had stains and the carpet was crunchy with debris. Awful.", 1, 10),
        ("Bathroom tiles cracked, visible mold in shower, toilet ran constantly. Basic maintenance.", 1, 8),
        ("Wallpaper peeling, carpet stained, lampshades dusty. Looks abandoned, not clean.", 2, 6),
        ("Found a used bandaid in the trash from a previous guest. Trash wasn't even emptied.", 1, 15),
    ],

    "Refund Delays": [
        ("Three-week refund wait and counting. Hotel admits the mistake but keeps saying 'processing'.", 1, 12),
        ("Been waiting six weeks for a refund after they cancelled our booking. Still nothing.", 1, 14),
        ("Refund nightmare — five calls and three emails, each person tells me something different.", 1, 10),
        ("They overcharged us $200 and have been 'processing the refund' for over a month.", 1, 11),
        ("Refund stuck in some queue. Customer service can't give a timeline. Disputed with the bank.", 1, 13),
        ("Two months and counting on a refund they admitted owing me. Disgraceful.", 1, 15),
        ("Refund requested after a flooded room. Six weeks later, 'still with accounting.'", 1, 16),
        ("Was promised refund in 5-7 business days. It's been a month.", 2, 8),
        ("They charged my card twice and I'm still trying to get the duplicate refunded. Weeks now.", 1, 12),
        ("Hotel said the refund went through. My card says otherwise. Going in circles.", 1, 10),
        ("Submitted refund request through their portal three weeks ago. No response, no update.", 2, 7),
        ("Refund delays are absurd. 'Their system' is the reason every time.", 1, 11),
        ("Disputing 'no-show' charge — I have screenshots of the cancellation. Still no refund.", 1, 13),
        ("Charged for the room AND the upgrade I never got. Refund 'processing' for 4 weeks.", 1, 14),
        ("$450 refund pending for 5 weeks. Spoke to 3 managers. None can give a timeline.", 1, 12),
    ],

    "Slow WiFi": [
        ("WiFi was painfully slow. As a remote worker who booked for fast internet — disaster.", 1, 9),
        ("Internet dropped every 15 minutes. IT said 'too many guests'. Invest in infrastructure.", 2, 6),
        ("Could barely load email on the WiFi here. Had to use my phone hotspot for everything.", 1, 7),
        ("The 'high-speed internet' loaded a basic webpage in 30 seconds. Unacceptable.", 2, 5),
        ("WiFi kept disconnecting during my video calls. Embarrassing during work meetings.", 1, 8),
        ("Premium WiFi tier was just as slow as the free one. Why charge for it?", 1, 10),
        ("Slow WiFi made working impossible. Ended up at the coffee shop down the street.", 2, 4),
        ("Connection speeds were prehistoric. Couldn't stream a movie without buffering constantly.", 2, 6),
        ("WiFi was so bad I cancelled my Zoom meeting and used a coworking space instead.", 1, 9),
        ("Hotel WiFi can't handle modern usage. Won't be returning if I need to work.", 1, 7),
        ("Booked specifically because the website advertised 'business-grade WiFi'. Joke.", 1, 11),
        ("WiFi worked at midnight but was unusable during the day. Bandwidth not enough for all guests.", 2, 5),
    ],

    "Rude Staff": [
        ("Front desk staff were rude. No greeting, no smile, just attitude.", 1, 10),
        ("Asked a simple question and got a shrug and an eye roll. Felt unwelcome.", 2, 6),
        ("Manager dismissed our complaint without listening. Made us feel like we were the problem.", 1, 12),
        ("Staff were chatting amongst themselves and ignored us at the front desk for ten minutes.", 1, 8),
        ("Concierge was condescending when we asked for restaurant recommendations.", 2, 5),
        ("Reception was abrupt and impatient. Acted like we were inconveniencing them.", 1, 7),
        ("Rude phone manners from the front desk — cut me off mid-sentence twice.", 1, 9),
        ("Got attitude when I asked for extra towels. Apparently a basic request was too much.", 2, 6),
        ("Restaurant staff was dismissive when we mentioned a food allergy. Scary and unprofessional.", 1, 11),
        ("Bellhop literally threw our bags onto the cart. Not professional at all.", 2, 4),
    ],

    "Long Phone Wait": [
        ("Nobody picks up the phone. When someone finally answers they put you back on hold.", 1, 8),
        ("Tried calling the front desk three times. Forty minutes of hold music each time.", 2, 6),
        ("Long phone wait every time we needed something. Easier to walk down 12 floors.", 1, 7),
        ("Called about a noise complaint. Was on hold so long I gave up and slept in the bathtub.", 1, 10),
        ("Phone system is broken. Can never get through to the right person.", 2, 5),
        ("Spent 45 minutes on hold trying to extend our checkout time. Insane.", 1, 8),
        ("Phone calls go unanswered or get transferred into oblivion. Useless.", 1, 6),
        ("Front desk doesn't pick up. Have to physically walk down every single time.", 2, 4),
    ],

    "Wrong Room": [
        ("Booked king bed, got two twins. 'That's all we have' was the entire response.", 1, 14),
        ("Reserved a suite, got a standard room. Honeymoon ruined and they wouldn't budge.", 1, 11),
        ("Wrong room category despite confirmation. Took three hours to sort out.", 2, 7),
        ("Booked accessible room for my mother. They put us on the 8th floor with a broken elevator.", 1, 12),
        ("Got the wrong room type. They said the upgrade was 'already sold to someone else'.", 1, 9),
        ("Anniversary trip and they put us in a room with two queens instead of the king we paid for.", 1, 15),
        ("Wrong room with a view of the parking lot. Paid extra for the ocean view.", 2, 6),
        ("Showed up to a room totally different from what we booked. No apology, no compensation.", 1, 10),
    ],

    "Broken AC/Heating": [
        ("AC was broken on a 95-degree day. Maintenance came twice, still didn't work.", 1, 9),
        ("Heating didn't work in January. Wore my coat to bed. Front desk did nothing.", 1, 11),
        ("AC unit sounded like a jet engine all night. Couldn't sleep at all.", 2, 7),
        ("Air conditioning leaked water all over the floor. Reported it, no fix in three days.", 1, 8),
        ("Heater wouldn't turn off, ran at 80 degrees all night. Sweltering.", 2, 6),
        ("Broken AC in the middle of summer. They wouldn't move us to another room.", 1, 10),
        ("AC blew warm air. Maintenance 'fixed it' three times. Still warm.", 1, 5),
    ],

    "Construction Noise": [
        ("Construction started at 7am every morning. No warning before we booked.", 1, 11),
        ("Jackhammers from the floor above for our entire stay. Couldn't move rooms.", 1, 13),
        ("Construction noise made it impossible to nap or work. Three days of misery.", 2, 7),
        ("Drilling and hammering from 6am. Hotel didn't mention any renovation work.", 1, 9),
        ("Heavy construction next door, no soundproofing. Slept maybe four hours total.", 1, 12),
        ("Building was actively under renovation. Should have been disclosed at booking.", 2, 6),
        ("Power tools all day. We left for the lobby to escape and even that was loud.", 1, 8),
    ],

    "Overpriced": [
        ("Overpriced — $300 a night for what felt like a $100 motel experience.", 1, 13),
        ("Resort fee added $50 a night for amenities that barely worked. Robbery.", 1, 11),
        ("Hidden charges everywhere. Final bill was 30% more than what was quoted.", 2, 10),
        ("Way too expensive for the quality. There are nicer hotels in the area for less.", 2, 6),
        ("Got nickel-and-dimed for everything. Even the gym had a fee. Ridiculous.", 1, 9),
        ("Paying premium prices for outdated rooms and slow service. Not worth it.", 2, 7),
        ("Resort fee, energy surcharge, destination fee — felt like a scam at checkout.", 1, 14),
    ],

    "Uncomfortable Bed": [
        ("Mattress was lumpy and uncomfortable. Asked to switch rooms, fully booked. Back pain all trip.", 2, 5),
        ("Bed felt like it was 20 years old. Springs poking, mattress sagging. Awful sleep.", 1, 8),
        ("Pillows were flat as pancakes and the duvet was barely thicker than a sheet.", 2, 4),
        ("Uncomfortable bed gave me back pain by day two. Couldn't get a refund or a switch.", 1, 7),
        ("The bed sloped to one side. Felt like sleeping on a hill.", 2, 6),
        ("Mattress was rock hard and the pillows were useless. Worst hotel sleep ever.", 1, 9),
    ],
}


# Target row count per issue type — sums to ~900
DISTRIBUTION = {
    # Positive (665)
    "Friendly Staff":      175,
    "Excellent Room":      155,
    "Perfect Location":    135,
    "Great Breakfast":     115,
    "Quiet Room":           85,
    # Negative (235)
    "Dirty Room":           40,
    "Refund Delays":        40,
    "Slow WiFi":            30,
    "Rude Staff":           25,
    "Long Phone Wait":      20,
    "Wrong Room":           20,
    "Broken AC/Heating":    15,
    "Construction Noise":   15,
    "Overpriced":           15,
    "Uncomfortable Bed":    15,
}


def create_database():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    cur.execute("DROP TABLE IF EXISTS google_reviews")
    cur.execute("""CREATE TABLE google_reviews (
        review_id INTEGER PRIMARY KEY AUTOINCREMENT,
        reviewer_name TEXT NOT NULL, review_text TEXT NOT NULL,
        rating INTEGER CHECK(rating BETWEEN 1 AND 5),
        review_date TEXT NOT NULL, likes INTEGER DEFAULT 0,
        review_source TEXT DEFAULT 'Google', branch_name TEXT NOT NULL,
        hotel_response TEXT, is_resolved TEXT DEFAULT 'No',
        resolved_date TEXT, time_resolved TEXT
    )""")

    cur.execute("DROP TABLE IF EXISTS admin_config")
    cur.execute("""CREATE TABLE admin_config (
        config_id INTEGER PRIMARY KEY AUTOINCREMENT,
        branch_name TEXT NOT NULL, review_source TEXT NOT NULL,
        api_key TEXT, place_id TEXT, last_refresh TEXT, is_active INTEGER DEFAULT 1
    )""")

    configs = [
        ("New York Inn",    "Google",      "AIzaSyDxR3k_FAKE_ny_12345",  "ChIJN1t_tDeuEmsR",    None, 1),
        ("New York Inn",    "Yelp",        "yelp_bearer_FAKE_ny_abc",    "new-york-inn-manhattan", None, 1),
        ("Miami Qualis",    "Google",      "AIzaSyDxR3k_FAKE_mi_67890",  "ChIJrTLr-GyuEmsR",    None, 1),
        ("Miami Qualis",    "TripAdvisor", "ta_FAKE_mi_xyz789",          "d12345678",           None, 1),
        ("Atlanta Express", "Google",      "AIzaSyDxR3k_FAKE_atl_11111", "ChIJIQBpAG2ahYAR",    None, 1),
        ("Atlanta Express", "Yelp",        "yelp_bearer_FAKE_atl_def",   "atlanta-express-hotel", None, 1),
        ("SFO Residency",   "Google",      "AIzaSyDxR3k_FAKE_sfo_22222", "ChIJIQBpAG2a_SFO",    None, 1),
        ("SFO Residency",   "TripAdvisor", "ta_FAKE_sfo_qrs456",         "d87654321",           None, 1),
    ]
    cur.executemany("INSERT INTO admin_config (branch_name,review_source,api_key,place_id,last_refresh,is_active) VALUES(?,?,?,?,?,?)", configs)

    names = ["James","Maria","Priya","Wei","Ahmed","Sarah","Raj","Emily","Carlos",
             "Aisha","David","Fatima","Kenji","Anna","Omar","Lisa","Vikram","Sophie",
             "Hassan","Rachel","Arjun","Elena","Chen","Nadia","Thomas","Deepa",
             "Grace","Ali","Megan","Ravi","Yuki","John","Zara","Michael","Ananya",
             "Pedro","Chloe","Tariq","Julia","Sana","Diego","Kavita","Liam","Mei",
             "Nikhil","Olivia","Hiroshi","Aaliyah","Tomas","Sienna","Akira","Leah"]
    initials = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    start = datetime(2026, 3, 9); end = datetime(2026, 4, 12)
    days = (end - start).days

    pos_resp = [
        "Thank you for your wonderful review! We look forward to welcoming you back!",
        "We truly appreciate your kind words.",
        "Lovely review — we'll pass compliments to the team!",
        "Glad you enjoyed your stay — see you next time!",
    ]
    neg_resp = [
        "We sincerely apologize. This has been escalated to management. Please contact guestservices@hotel.com.",
        "This does not meet our standards. Taking immediate action.",
        "We're so sorry. Issues addressed with our teams.",
        "Refund processed — should appear within 5-7 business days.",
        "Thank you for raising this. Investigating with our team.",
    ]

    rows = []
    for issue, count in DISTRIBUTION.items():
        templates = TEMPLATES[issue]
        for i in range(count):
            text, rating, ml = templates[i % len(templates)]
            nm = f"{random.choice(names)} {random.choice(initials)}."
            dt = start + timedelta(days=random.randint(0, days),
                                   hours=random.randint(6, 23),
                                   minutes=random.randint(0, 59))
            ds = dt.strftime("%Y-%m-%d %H:%M:%S")
            lk = random.randint(0, min(4, ml)) if random.random() < 0.6 else random.randint(0, ml)
            br = random.choice(BRANCHES); src = random.choice(SOURCES)
            hr, ir, rd, tr = None, "No", None, None
            if rating >= 4 and random.random() < 0.6:
                hr = random.choice(pos_resp); ir = "Yes"
                rd = (dt + timedelta(days=random.randint(1, 3))).strftime("%Y-%m-%d %H:%M:%S")
            elif rating <= 2 and random.random() < 0.45:
                hr = random.choice(neg_resp)
                if random.random() < 0.55:
                    ir = "Yes"
                    rd = (dt + timedelta(days=random.randint(2, 10))).strftime("%Y-%m-%d %H:%M:%S")
                    tr = rd
            rows.append((nm, text, rating, ds, lk, src, br, hr, ir, rd, tr))

    random.shuffle(rows)

    cur.executemany(
        "INSERT INTO google_reviews (reviewer_name,review_text,rating,review_date,likes,"
        "review_source,branch_name,hotel_response,is_resolved,resolved_date,time_resolved) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?)", rows)
    conn.commit()

    cur.execute("SELECT AVG(rating), COUNT(*) FROM google_reviews")
    avg, n = cur.fetchone()
    print(f"Created {DB_PATH}: {n} reviews, avg rating {avg:.2f}")
    print(f"Issue distribution targets: {sum(DISTRIBUTION.values())} rows across "
          f"{len(DISTRIBUTION)} themes")
    conn.close()


if __name__ == "__main__":
    create_database()