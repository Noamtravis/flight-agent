from app.models import FlightOption, Segment
from app.ranking import Preferences, dedupe, rank


def opt(id, price, minutes, stops, dep="2027-04-20 08:00", airline="El Al", fn=None):
    seg = Segment(airline, fn or id, "TLV", "BKK", dep, dep, minutes)
    return FlightOption(id, "TLV", "BKK", "2027-04-20", None, price, "ILS",
                        minutes, stops, [airline], [seg])


def test_price_weight_picks_cheapest():
    options = [opt("a", 3000, 700, 0), opt("b", 2000, 1200, 2), opt("c", 2500, 900, 1)]
    top = rank(options, {"price": 1, "duration": 0, "stops": 0})
    assert top[0].option.id == "b"


def test_duration_weight_picks_fastest():
    options = [opt("a", 3000, 700, 0), opt("b", 2000, 1200, 2)]
    top = rank(options, {"price": 0, "duration": 1, "stops": 0})
    assert top[0].option.id == "a"


def test_hard_filters():
    options = [opt("a", 3000, 700, 0), opt("b", 2000, 1200, 2, airline="Wizz Air")]
    assert [s.option.id for s in rank(options, prefs=Preferences(max_stops=1))] == ["a"]
    assert [s.option.id for s in rank(options, prefs=Preferences(avoid_airlines=["wizz air"]))] == ["a"]
    assert rank(options, prefs=Preferences(max_price=100)) == []


def test_departure_window_is_soft():
    options = [opt("night", 2000, 700, 0, dep="2027-04-20 03:00"),
               opt("morning", 2000, 700, 0, dep="2027-04-20 09:00")]
    top = rank(options, {"departure_time": 1, "price": 0, "duration": 0, "stops": 0},
               Preferences(earliest_departure_hour=8, latest_departure_hour=12))
    assert top[0].option.id == "morning"
    assert top[1].score < 1


def test_dedupe_keeps_cheapest():
    a = opt("a", 3000, 700, 0, fn="LY81")
    b = opt("b", 2800, 700, 0, fn="LY81")
    assert [o.id for o in dedupe([a, b])] == ["b"]
