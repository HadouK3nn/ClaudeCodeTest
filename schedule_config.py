from datetime import datetime

WEEKLY_SCHEDULE = {
    0: ("HVAC",    "San Francisco California"),   # Monday
    1: ("Plumber", "Chicago Illinois"),            # Tuesday
    2: ("Roofer",  "Columbus Ohio"),               # Wednesday
    3: ("HVAC",    "Seattle Washington"),          # Thursday
    4: ("Plumber", "Portland Oregon"),             # Friday
    5: ("Roofer",  "Indianapolis Indiana"),        # Saturday
    6: ("HVAC",    "Los Angeles California"),      # Sunday
}

def get_todays_target():
    day = datetime.now().weekday()
    return WEEKLY_SCHEDULE[day]
