from dataclasses import dataclass


@dataclass(frozen=True)
class BenchmarkItem:
    id: str
    category: str
    question: str
    expected_answer: str


BENCHMARK_ITEMS: list[BenchmarkItem] = [
    BenchmarkItem("B01", "arithmetic", "What is 17 * 23 + 9?", "400"),
    BenchmarkItem("B02", "arithmetic", "A train travels 60 km/h for 3.5 hours. How many km does it travel?", "210"),
    BenchmarkItem("B03", "logic", "All bloops are razzies and all razzies are lazzies. Are all bloops lazzies? (yes/no)", "yes"),
    BenchmarkItem("B04", "arithmetic", "If 3 apples cost $1.50, how much do 7 apples cost in dollars?", "3.5"),
    BenchmarkItem("B05", "geometry", "A rectangle has length 14 and width 9. What is its area?", "126"),
    BenchmarkItem("B06", "logic", "If it rains, the ground gets wet. It is raining. Is the ground wet? (yes/no)", "yes"),
    BenchmarkItem("B07", "arithmetic", "What is 25% of 240?", "60"),
    BenchmarkItem("B08", "logic", "What is the next number in the sequence: 2, 6, 12, 20, 30, ...?", "42"),
    BenchmarkItem("B09", "logic", "If 5 machines take 5 minutes to make 5 widgets, how many minutes would 100 machines take to make 100 widgets?", "5"),
    BenchmarkItem("B10", "arithmetic", "What is the sum of the first 10 positive integers?", "55"),
    BenchmarkItem("B11", "arithmetic", "A shirt costs $40 after a 20% discount. What was its original price in dollars?", "50"),
    BenchmarkItem("B12", "logic", "Is 97 a prime number? (yes/no)", "yes"),
    BenchmarkItem("B13", "geometry", "A clock shows 3:15. What is the angle in degrees between the hour and minute hands?", "7.5"),
    BenchmarkItem("B14", "logic", "Alice is taller than Bob, and Bob is taller than Carol. Who is the tallest?", "alice"),
    BenchmarkItem("B15", "probability", "A box has 4 red and 6 blue balls. What is the probability of drawing a red ball as a decimal?", "0.4"),
    BenchmarkItem("B16", "arithmetic", "Convert 2 hours and 45 minutes into minutes.", "165"),
    BenchmarkItem("B17", "geometry", "What is the perimeter of a square with area 81?", "36"),
    BenchmarkItem("B18", "arithmetic", "What is the average of 12, 18, 24, and 30?", "21"),
    BenchmarkItem("B19", "algebra", "If 3x + 7 = 28, what is x?", "7"),
    BenchmarkItem("B20", "arithmetic", "You bought 3 notebooks at $4 each and a pen for $2. What is the total cost in dollars?", "14"),
]
