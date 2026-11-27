"""100 small extra abilities for Jarvis: sums, converters, electronics, dates, words, games and Pi checks.

None of them moves the arm, changes a file or uses the internet. Each takes one line of text and returns
one line of text. Jarvis uses them through one chat tool, use_ability.
To add one: write a function under @ability("hint"), taking the text. The hint says what to type.
"""
import ast
import calendar
import math
import operator
import os
import random
import re
import shutil
import statistics
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from arm import DEFAULT_PULSE_RANGE, JOINTS, PULSE_RANGE, check_angle
from moves import MOVES

MAX_INPUT = 500
ABILITIES = {}


def ability(hint):
    def add(function):
        ABILITIES[function.__name__] = (function, hint)
        return function
    return add


def use(name, text):
    if name not in ABILITIES:
        raise ValueError(f"There's no ability called {name}.")
    if not isinstance(text, str) or len(text) > MAX_INPUT:
        raise ValueError("The input must be text, up to 500 characters.")
    function, hint = ABILITIES[name]
    try:
        return str(function(text.strip()))[:1000]
    except (ArithmeticError, IndexError, KeyError, TypeError, ValueError, SyntaxError, RecursionError) as problem:
        raise ValueError(f"{name} couldn't use that. It needs: {hint or 'nothing'}. {problem}"[:300]) from None
    except OSError:
        raise ValueError("The Pi couldn't read that.") from None


def menu():
    return "; ".join(f"{name} ({hint})" if hint else name for name, (_, hint) in ABILITIES.items())


# ---- helpers ----
def _nums(text, count=None, low=-1e12, high=1e12):
    found = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?|-?\.\d+", re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))(?!\d{3},\s)", ",", text))]
    if not found or (count and len(found) != count):
        raise ValueError(f"Give {count or 'some'} number{'' if count == 1 else 's'}.")
    if len(found) > 100 or any(not low <= n <= high for n in found):
        raise ValueError("That's too many numbers, or one is too big or too small.")
    return found


def _whole(text, count=1, low=-10**9, high=10**9):
    found = _nums(text, count)
    if any(n != int(n) or not low <= n <= high for n in found):
        raise ValueError(f"Use whole numbers from {low} to {high}.")
    return [int(n) for n in found]


def _fmt(n):
    if not math.isfinite(n):
        raise ValueError("The answer is too big.")
    text = f"{n:.4f}".rstrip("0").rstrip(".") if abs(n) >= 0.001 or n == 0 else f"{n:.3g}"
    return "0" if text == "-0" else text


def _positive(values):
    if any(v <= 0 for v in values):
        raise ValueError("The numbers must be above zero.")
    return values


def _items(text):
    found = [p.strip() for p in text.split(",") if p.strip()]
    if not found:
        raise ValueError("Give a list with commas.")
    return found


def _text(text):
    if not text:
        raise ValueError("Give some words.")
    return text


def _days(text, count):
    found = re.findall(r"\d{4}-\d{2}-\d{2}", text)
    if len(found) != count:
        raise ValueError(f"Give {count} date{'' if count == 1 else 's'} like 2026-12-25.")
    return [date.fromisoformat(d) for d in found]


def _convert(text, factor, unit_in, unit_out):
    n = _nums(text, 1)[0]
    return f"{_fmt(n)} {unit_in} is {_fmt(n * factor)} {unit_out}."


# ---- sums (20) ----
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
             ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos}


def _work_out(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return float(node.value)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
        base, power = _work_out(node.left), _work_out(node.right)
        if abs(power) > 50 or abs(base) > 1e6:
            raise ValueError("That power is too big.")
        answer = base ** power
        if isinstance(answer, complex):
            raise ValueError("That has no ordinary answer.")
        return answer
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](_work_out(node.left), _work_out(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPERATORS:
        return OPERATORS[type(node.op)](_work_out(node.operand))
    raise ValueError("Only numbers and + - * / % ** ( ) work.")


@ability("a sum like (3+4)*2")
def calculate(t):
    return _fmt(_work_out(ast.parse(t.replace("^", "**"), mode="eval").body))


@ability("percent, number")
def percent_of(t):
    p, n = _nums(t, 2)
    return f"{_fmt(p)} percent of {_fmt(n)} is {_fmt(p * n / 100)}."


@ability("old, new")
def percent_change(t):
    a, b = _nums(t, 2)
    return f"A change of {_fmt((b - a) / abs(a) * 100)} percent."


@ability("numbers")
def add_up(t):
    return f"The total is {_fmt(math.fsum(_nums(t)))}."


@ability("numbers")
def average(t):
    return f"The average is {_fmt(statistics.fmean(_nums(t)))}."


@ability("numbers")
def median(t):
    return f"The middle value is {_fmt(statistics.median(_nums(t)))}."


@ability("numbers")
def smallest_and_largest(t):
    n = _nums(t)
    return f"Smallest {_fmt(min(n))}, largest {_fmt(max(n))}."


@ability("numbers")
def sort_numbers(t):
    return ", ".join(_fmt(n) for n in sorted(_nums(t)))


@ability("number")
def square_root(t):
    return _fmt(math.sqrt(_nums(t, 1)[0]))


@ability("whole number")
def is_prime(t):
    n = _whole(t, 1, 0, 10**9)[0]
    prime = n > 1 and all(n % i for i in range(2, math.isqrt(n) + 1))
    return f"{n} is {'a' if prime else 'not a'} prime number."


@ability("whole number from 2")
def prime_factors(t):
    n, found, i = _whole(t, 1, 2, 10**9)[0], [], 2
    while i * i <= n:
        while n % i == 0:
            found.append(i)
            n //= i
        i += 1
    return " x ".join(str(f) for f in found + ([n] if n > 1 else []))


@ability("two whole numbers")
def biggest_common_factor(t):
    return str(math.gcd(*_whole(t, 2)))


@ability("two whole numbers")
def smallest_common_multiple(t):
    return str(math.lcm(*_whole(t, 2)))


@ability("top, bottom")
def simplify_fraction(t):
    a, b = _whole(t, 2)
    if b == 0:
        raise ValueError("The bottom can't be zero.")
    g = math.gcd(a, b) * (-1 if b < 0 else 1)
    return f"{a // g}/{b // g}"


@ability("number, decimal places")
def round_number(t):
    n, places = _nums(t, 2)
    if not 0 <= places <= 10:
        raise ValueError("Use 0 to 10 places.")
    return f"{n:.{int(places)}f}"


@ability("1 to 3999")
def roman_numeral(t):
    n, out = _whole(t, 1, 1, 3999)[0], ""
    for value, letters in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"),
                           (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        out += letters * (n // value)
        n %= value
    return out


@ability("0 to 100")
def factorial(t):
    return str(math.factorial(_whole(t, 1, 0, 100)[0]))


@ability("how many, 1 to 50")
def fibonacci(t):
    out, a, b = [], 0, 1
    for _ in range(_whole(t, 1, 1, 50)[0]):
        out.append(str(a))
        a, b = b, a + b
    return ", ".join(out)


@ability("whole number")
def times_table(t):
    n = _whole(t, 1, -10000, 10000)[0]
    return ", ".join(f"{i} x {n} = {i * n}" for i in range(1, 13))


@ability("two short sides")
def triangle_long_side(t):
    return f"The long side is {_fmt(math.hypot(*_positive(_nums(t, 2))))}."


# ---- converters (18) ----
@ability("inches")
def inches_to_mm(t):
    return _convert(t, 25.4, "inches", "millimetres")


@ability("mm")
def mm_to_inches(t):
    return _convert(t, 1 / 25.4, "millimetres", "inches")


@ability("feet")
def feet_to_metres(t):
    return _convert(t, 0.3048, "feet", "metres")


@ability("metres")
def metres_to_feet(t):
    return _convert(t, 1 / 0.3048, "metres", "feet")


@ability("miles")
def miles_to_km(t):
    return _convert(t, 1.609344, "miles", "kilometres")


@ability("km")
def km_to_miles(t):
    return _convert(t, 1 / 1.609344, "kilometres", "miles")


@ability("pounds")
def pounds_to_kg(t):
    return _convert(t, 0.45359237, "pounds", "kilograms")


@ability("kg")
def kg_to_pounds(t):
    return _convert(t, 1 / 0.45359237, "kilograms", "pounds")


@ability("ounces")
def ounces_to_grams(t):
    return _convert(t, 28.349523125, "ounces", "grams")


@ability("US gallons")
def gallons_to_litres(t):
    return _convert(t, 3.785411784, "US gallons", "litres")


@ability("US cups")
def cups_to_ml(t):
    return _convert(t, 236.5882365, "US cups", "millilitres")


@ability("degrees F")
def fahrenheit_to_celsius(t):
    n = _nums(t, 1)[0]
    return f"{_fmt(n)} F is {_fmt((n - 32) * 5 / 9)} C."


@ability("degrees C")
def celsius_to_fahrenheit(t):
    n = _nums(t, 1)[0]
    return f"{_fmt(n)} C is {_fmt(n * 9 / 5 + 32)} F."


@ability("mph")
def mph_to_kmh(t):
    return _convert(t, 1.609344, "miles per hour", "kilometres per hour")


@ability("whole number")
def to_binary(t):
    return f"{_whole(t, 1, 0)[0]:b}"


@ability("binary digits")
def from_binary(t):
    if len(t) > 64:
        raise ValueError("Too long.")
    return str(int(t, 2))


@ability("whole number")
def to_hex(t):
    return f"{_whole(t, 1, 0)[0]:X}"


@ability("hex digits")
def from_hex(t):
    if len(t) > 16:
        raise ValueError("Too long.")
    return str(int(t, 16))


# ---- electronics, the arm and 3D printing (18) ----
@ability("amps, ohms")
def ohms_law_volts(t):
    i, r = _nums(t, 2)
    return f"{_fmt(i * r)} volts."


@ability("volts, ohms")
def ohms_law_amps(t):
    v, r = _nums(t, 2)
    return f"{_fmt(v / r)} amps."


@ability("volts, amps")
def ohms_law_ohms(t):
    v, i = _nums(t, 2)
    return f"{_fmt(v / i)} ohms."


@ability("volts, amps")
def watts(t):
    v, i = _nums(t, 2)
    return f"{_fmt(v * i)} watts."


@ability("supply volts, LED volts, milliamps")
def led_resistor(t):
    supply, led, ma = _positive(_nums(t, 3))
    if led >= supply:
        raise ValueError("The supply must be higher than the LED voltage.")
    return f"At least {_fmt((supply - led) / (ma / 1000))} ohms."


@ability("ohms, ohms...")
def resistors_in_series(t):
    return f"{_fmt(math.fsum(_positive(_nums(t))))} ohms."


@ability("ohms, ohms...")
def resistors_in_parallel(t):
    return f"{_fmt(1 / math.fsum(1 / r for r in _positive(_nums(t))))} ohms."


@ability("volts, top ohms, bottom ohms")
def voltage_divider(t):
    v, a, b = _positive(_nums(t, 3))
    return f"{_fmt(v * b / (a + b))} volts."


@ability("battery mAh, load mA")
def battery_hours(t):
    capacity, load = _positive(_nums(t, 2))
    return f"About {_fmt(capacity / load)} hours at best; usually a bit less."


@ability("ohms, 10 to 9.9 million")
def resistor_colours(t):
    n = _nums(t, 1, 10, 9.9e6)[0]
    names = ["black", "brown", "red", "orange", "yellow", "green", "blue", "violet", "grey", "white"]
    power = math.floor(math.log10(n)) - 1
    two = round(n / 10 ** power)
    if two == 100:
        two, power = 10, power + 1
    return f"{names[two // 10]}, {names[two % 10]}, {names[power]} (nearest two-figure value)."


@ability("joint, angle")
def servo_pulse(t):
    joint = t.split(",")[0].strip().lower()
    angle = _nums(t, 1)[0]
    check_angle(joint, angle)
    low, high = PULSE_RANGE.get(joint, DEFAULT_PULSE_RANGE)
    return f"{joint} at {_fmt(angle)} degrees is a {low + angle / 180 * (high - low):.0f} microsecond pulse."


@ability("driving teeth, driven teeth")
def gear_ratio(t):
    a, b = _positive(_nums(t, 2))
    return f"The driven gear turns {_fmt(a / b)} times for each turn of the driving gear."


@ability("servo degrees")
def platform_travel(t):
    n = _nums(t, 1, -180, 180)[0]
    return f"{_fmt(n)} degrees moves the platform about {n * math.pi * 16 / 180:.1f} millimetres."


@ability("")
def joint_limits(t):
    return "; ".join(f"{j} {low} to {high}" for j, (_, low, high) in JOINTS.items())


@ability("")
def list_routines(t):
    return ", ".join(MOVES)


@ability("grams, price per kg")
def filament_cost(t):
    grams, price = _positive(_nums(t, 2))
    return f"About {grams / 1000 * price:.2f}."


@ability("grams of 1.75 mm PLA")
def filament_length(t):
    grams = _positive(_nums(t, 1))[0]
    return f"About {grams / 1.24 / (math.pi * 0.0875 ** 2) / 100:.1f} metres."


@ability("hours, minutes")
def print_finish_time(t):
    h, m = _nums(t, 2, 0, 1000)
    return (datetime.now() + timedelta(hours=h, minutes=m)).strftime("It should finish at %H:%M on %A.")


# ---- dates and times (12) ----
@ability("")
def today(t):
    return datetime.now().strftime("%A %d %B %Y")


@ability("")
def time_now(t):
    return datetime.now().strftime("%H:%M")


@ability("date YYYY-MM-DD")
def day_of_week(t):
    return _days(t, 1)[0].strftime("%A")


@ability("date YYYY-MM-DD")
def days_until(t):
    n = (_days(t, 1)[0] - date.today()).days
    return f"{n} days to go." if n > 0 else "That's today." if n == 0 else f"That was {-n} days ago."


@ability("two dates YYYY-MM-DD")
def days_between(t):
    a, b = _days(t, 2)
    return f"{abs((b - a).days)} days."


@ability("date YYYY-MM-DD, days")
def add_days(t):
    day = _days(t, 1)[0]
    n = _whole(re.sub(r"\d{4}-\d{2}-\d{2}", "", t), 1, -100000, 100000)[0]
    return (day + timedelta(days=n)).strftime("%A %d %B %Y")


@ability("birthday YYYY-MM-DD")
def days_old(t):
    n = (date.today() - _days(t, 1)[0]).days
    if n < 0:
        raise ValueError("That's in the future.")
    return f"{n} days old."


@ability("birthday YYYY-MM-DD")
def next_birthday(t):
    born, now = _days(t, 1)[0], date.today()
    for year in (now.year, now.year + 1):
        day = date(year, 3, 1) if (born.month, born.day) == (2, 29) and not calendar.isleap(year) else born.replace(year=year)
        if day >= now:
            return f"{(day - now).days} days until {day.strftime('%A %d %B')}."


@ability("year")
def leap_year(t):
    y = _whole(t, 1, 1, 9999)[0]
    return f"{y} is {'a' if calendar.isleap(y) else 'not a'} leap year."


@ability("")
def week_number(t):
    return f"Week {date.today().isocalendar()[1]}."


@ability("")
def days_left_this_year(t):
    now = date.today()
    return f"{(date(now.year, 12, 31) - now).days} days left."


@ability("")
def moon_phase(t):
    age = ((time.time() - 947182440) / 86400) % 29.530588853
    names = ["new moon", "waxing crescent", "first quarter", "waxing gibbous", "full moon", "waning gibbous",
             "last quarter", "waning crescent"]
    return f"About a {names[int(age / 29.530588853 * 8 + 0.5) % 8]}."


# ---- words (14) ----
MORSE = dict(zip("abcdefghijklmnopqrstuvwxyz0123456789",
                 (".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- -. --- .--. --.- .-. ... - ..- ...- .-- -..- "
                  "-.-- --.. ----- .---- ..--- ...-- ....- ..... -.... --... ---.. ----.").split()))


@ability("text")
def count_words(t):
    return f"{len(t.split())} words."


@ability("text")
def count_letters(t):
    return f"{sum(c.isalpha() for c in t)} letters."


@ability("text")
def count_vowels(t):
    return f"{sum(c in 'aeiou' for c in t.lower())} vowels."


@ability("text")
def reverse_text(t):
    return _text(t)[::-1]


@ability("text")
def is_palindrome(t):
    s = [c for c in _text(t).lower() if c.isalnum()]
    return "Yes, it reads the same backwards." if s and s == s[::-1] else "No, it isn't a palindrome."


@ability("text")
def capitals(t):
    return _text(t).upper()


@ability("text")
def small_letters(t):
    return _text(t).lower()


@ability("text")
def title_case(t):
    return " ".join(w[:1].upper() + w[1:].lower() for w in _text(t).split())


@ability("words with commas")
def alphabetical(t):
    return ", ".join(sorted(_items(t), key=str.lower))


@ability("text")
def acronym(t):
    return "".join(w[0].upper() for w in _text(t).split())


@ability("text")
def to_morse(t):
    return " / ".join(" ".join(MORSE[c] for c in w if c in MORSE) for w in _text(t).lower().split())


@ability("dots and dashes, / between words")
def from_morse(t):
    back = {v: k for k, v in MORSE.items()}
    return " ".join("".join(back[c] for c in w.split()) for w in _text(t).split("/"))


@ability("shift 1 to 25, then text")
def secret_code(t):
    shift, words = t.split(None, 1)
    n = _whole(shift, 1, -25, 25)[0]
    return "".join(chr((ord(c.lower()) - 97 + n) % 26 + 97) if c.isascii() and c.isalpha() else c for c in words.lstrip(", "))


@ability("text")
def pig_latin(t):
    out = []
    for w in _text(t).lower().split():
        i = next((k for k, c in enumerate(w) if c in "aeiou"), 0)
        out.append(w + "way" if i == 0 else w[i:] + w[:i] + "ay")
    return " ".join(out)


# ---- games and fun (10) ----
@ability("")
def flip_coin(t):
    return random.choice(["Heads.", "Tails."])


@ability("how many dice, sides")
def roll_dice(t):
    n, sides = _whole(t, 2, 1, 100) if t else (1, 6)
    rolls = [random.randint(1, max(2, sides)) for _ in range(min(n, 20))]
    return f"{', '.join(map(str, rolls))}. Total {sum(rolls)}."


@ability("lowest, highest")
def random_number(t):
    a, b = sorted(_whole(t, 2))
    return str(random.randint(a, b))


@ability("choices with commas")
def pick_one(t):
    return random.choice(_items(t))


@ability("items with commas")
def shuffle_list(t):
    found = _items(t)
    random.shuffle(found)
    return ", ".join(found)


@ability("a yes or no question")
def fortune(t):
    return random.choice(["Almost certainly.", "I rather doubt it.", "The signs are good.", "Not today.", "Ask me after tea.",
                          "Without question.", "The outlook is foggy.", "I would not bet the biscuits on it."])


@ability("rock, paper or scissors")
def rock_paper_scissors(t):
    options = ["rock", "paper", "scissors"]
    you, me = options.index(t.lower()), random.randrange(3)
    return f"I chose {options[me]}. " + ["A draw.", "You win.", "I win."][(you - me) % 3]


@ability("")
def draw_card(t):
    rank = random.choice(["ace", *map(str, range(2, 11)), "jack", "queen", "king"])
    return f"The {rank} of {random.choice(['hearts', 'clubs', 'diamonds', 'spades'])}."


@ability("")
def riddle(t):
    return random.choice([
        "I have teeth but never bite, and I turn all day. Answer: a gear.",
        "The more of me there is, the less you see. Answer: darkness.",
        "I have a face and two hands but no arms. Answer: a clock.",
        "I get wetter the more I dry. Answer: a towel.",
        "I follow you all day and vanish at night. Answer: your shadow."])


@ability("")
def robot_joke(t):
    return random.choice([
        "Why did the servo get promoted? It always took the right angle.",
        "Why was the robot arm so calm? It had everything in hand.",
        "What does a tired robot do? It recharges its opinions.",
        "Why don't gears argue? They always mesh.",
        "Why did the claw fail its exam? It couldn't grasp the question."])


# ---- checking on the Pi (8) ----
@ability("")
def pi_temperature(t):
    c = int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
    return f"The Pi is at {c:.1f} C" + (", which is hot." if c >= 80 else ", which is fine.")


@ability("")
def pi_uptime(t):
    s = float(Path("/proc/uptime").read_text().split()[0])
    return f"The Pi has been on for {int(s // 86400)} days, {int(s % 86400 // 3600)} hours and {int(s % 3600 // 60)} minutes."


@ability("")
def disk_space(t):
    d = shutil.disk_usage("/")
    return f"{d.free / 1e9:.1f} GB free of {d.total / 1e9:.1f} GB."


@ability("")
def memory_free(t):
    info = dict(re.findall(r"(\w+):\s+(\d+)", Path("/proc/meminfo").read_text()))
    return f"{int(info['MemAvailable']) / 1e6:.1f} GB free of {int(info['MemTotal']) / 1e6:.1f} GB."


@ability("")
def pi_busyness(t):
    load = float(Path("/proc/loadavg").read_text().split()[0])
    return f"The Pi is about {load / (os.cpu_count() or 1) * 100:.0f} percent busy."


@ability("")
def wifi_signal(t):
    lines = Path("/proc/net/wireless").read_text().splitlines()[2:]
    if not lines:
        return "The Pi isn't on Wi-Fi."
    level = float(lines[0].split()[3])
    return f"Wi-Fi signal {level:.0f} dBm, which is {'good' if level > -60 else 'okay' if level > -72 else 'weak'}."


@ability("")
def pi_model(t):
    return Path("/proc/device-tree/model").read_bytes().decode("utf-8", "replace").strip("\0 \n")


@ability("")
def servo_board_bus(t):
    return "The servo bus is on." if Path("/dev/i2c-1").exists() else "The servo bus isn't switched on."
