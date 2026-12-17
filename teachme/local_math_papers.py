"""Original, parameterised written questions for Elementary and Additional Mathematics."""

from collections.abc import Callable
from random import Random

from teachme.local_exam_rubrics import Problem, algebra, number, problem, text

Factory = Callable[[Random], Problem]


def ratio(rng: Random) -> Problem:
    a, b = rng.choice(((2, 3), (3, 5), (4, 7), (5, 8)))
    n = rng.randint(3, 22)
    return problem(
        f"A paint mixture has blue to white paint in the ratio {a}:{b}. The batch contains {(a+b)*n} L.",
        number("Find the volume of blue paint in litres.", a*n),
        number("Find the volume of white paint in litres.", b*n),
        number("What fraction of the mixture is blue?", f"{a}/{a+b}"),
        number("How many litres of white paint are needed for a double batch?", 2*b*n),
    )


def price(rng: Random) -> Problem:
    price = 20*rng.randint(4, 21)
    rate = rng.choice((10, 15, 20, 25, 30))
    discount = price*rate//100
    return problem(
        f"A shop cuts the price of a desk from ${price} by {rate}%. Delivery costs $18.",
        number("Find the discount in dollars.", discount),
        number("Find the sale price in dollars before delivery.", price-discount),
        number("Find the total paid in dollars.", price-discount+18),
        number("By how many dollars does this total differ from the original desk price?", abs(discount-18)),
    )


def speed(rng: Random) -> Problem:
    a, b = rng.randint(3, 15), rng.randint(3, 15)
    return problem(
        f"A cyclist covers {a} km in 30 minutes, then {b} km in 15 minutes on the same trip.",
        number("Find the first leg's average speed in km/h.", 2*a),
        number("Find the second leg's average speed in km/h.", 4*b),
        number("Find the total time in hours.", "3/4"),
        number("Find the average speed in km/h for the whole trip.", f"{4*(a+b)}/3"),
    )


def linear(rng: Random) -> Problem:
    a, b, n = rng.randint(2, 8), rng.randint(2, 20), rng.randint(3, 14)
    return problem(
        f"The line has equation y = {a}x + {b}. A point P on the line has y-coordinate {a*n+b}.",
        number("State the gradient.", a),
        number("Find the x-coordinate of P.", n),
        number("Find the x-intercept.", f"-{b}/{a}"),
        algebra("Give an expression in x for y on the parallel line through (0, 3).", f"{a}*x+3"),
    )


def rectangle(rng: Random) -> Problem:
    a, b = rng.randint(3, 15), rng.randint(16, 30)
    return problem(
        f"A rectangular room is {a} m wide and {b} m long. It is represented at a scale of 1:100.",
        number("Find its perimeter in metres.", 2*(a+b)),
        number("Find its floor area in square metres.", a*b),
        number("Find its length on the plan in centimetres.", b),
        number("Find its floor area on the plan in square centimetres.", a*b),
    )


def ramp(rng: Random) -> Problem:
    n = rng.randint(2, 14)
    return problem(
        f"A ramp rises {3*n} cm over a horizontal distance of {4*n} cm, forming a right triangle.",
        number("Find the length of the ramp in centimetres.", 5*n),
        number("Find the sine of the angle between the ramp and the ground.", "3/5"),
        number("Find the tangent of that angle.", "3/4"),
        number("Find the angle in degrees to one decimal place.", "36.9", tolerance=0.05),
    )


def chance(rng: Random) -> Problem:
    r, b = rng.randint(3, 12), rng.randint(4, 14)
    total = r+b
    return problem(
        f"A bag contains {r} red and {b} blue counters. Draws are uniform at random without replacement.",
        number("Find the probability the first counter is red.", f"{r}/{total}"),
        number("Given the first is red, find the probability the second is blue.", f"{b}/{total-1}"),
        number("Find the probability of red followed by blue.", f"{r*b}/{total*(total-1)}"),
        number("Find the probability that both counters have the same colour.", f"{r*(r-1)+b*(b-1)}/{total*(total-1)}"),
    )


def statistics(rng: Random) -> Problem:
    a, d = rng.randint(2, 18), rng.randint(2, 8)
    return problem(
        f"Five scores are {a}, {a+d}, {a+d}, {a+2*d} and {a+4*d}.",
        number("Find the median.", a+d),
        number("Find the range.", 4*d),
        number("Find the mean.", f"{5*a+8*d}/5"),
        number("Find the score that could be added without changing the mean.", f"{5*a+8*d}/5"),
    )


def sets(rng: Random) -> Problem:
    a, b, both, neither = (rng.randint(6, 18) for _ in range(4))
    union = a+b+both
    return problem(
        f"In a class, {a+both} students take art, {b+both} take music, {both} take both, and {neither} take neither.",
        number("How many take only art?", a),
        number("How many take at least one of the two?", union),
        number("How many students are in the class?", union+neither),
        number("Find the probability that a random student takes exactly one subject.", f"{a+b}/{union+neither}"),
    )


def matrices(rng: Random) -> Problem:
    a, b, c, d = (rng.randint(2, 14) for _ in range(4))
    return problem(
        f"The two rows of a sales matrix are [{a}, {b}] and [{c}, {d}]. Rows represent shops; columns represent books and pens. A book costs $5 and a pen costs $2.",
        number("Find total book sales in units across both shops.", a+c),
        number("Find shop 1's revenue in dollars.", 5*a+2*b),
        number("Find shop 2's revenue in dollars.", 5*c+2*d),
        number("Find the two shops' combined revenue in dollars.", 5*(a+c)+2*(b+d)),
    )


def circle(rng: Random) -> Problem:
    angle = rng.randint(30, 75)
    return problem(
        f"ABCD is a convex cyclic quadrilateral. Angle ABC is {angle}° and angle BCD is 105°.",
        number("Find angle ADC in degrees.", 180-angle),
        number("Find angle DAB in degrees.", 75),
        number("Find the sum of the angles at A and C in degrees.", 180),
    )


def vectors(rng: Random) -> Problem:
    a, b = rng.randint(2, 12), rng.randint(3, 15)
    return problem(
        f"O is the origin, A is ({a}, {b}) and B is ({-a}, {3*b}). M is the midpoint of AB.",
        number("Find the x-component of vector AB.", -2*a),
        number("Find the y-component of vector AB.", 2*b),
        number("Find the y-coordinate of M.", 2*b),
        number("Find the length of OM.", 2*b),
    )



def prime_factors(rng: Random) -> Problem:
    a, b = rng.randint(2, 4), rng.randint(2, 4)
    low = 2**a * 3
    high = 2 * 3**b
    return problem(
        f"Consider the positive integers {low} and {high}.",
        number("Find their highest common factor.", 6),
        number("Find their lowest common multiple.", 2**a * 3**b),
        number("Find the exponent of 2 in the prime factorisation of their product.", a+1),
        number("Find the exponent of 3 in the prime factorisation of their product.", b+1),
    )


def sequence(rng: Random) -> Problem:
    start, step = rng.randint(2, 16), rng.randint(3, 12)
    return problem(
        f"An arithmetic sequence begins {start}, {start+step}, {start+2*step}, {start+3*step}. The first term has index x = 1.",
        number("Find the fifth term.", start+4*step),
        algebra("Give an expression in x for the term at index x.", f"{start}+{step}*(x-1)"),
        number("Find the term at index 20.", start+19*step),
        number(f"Find the index of the term {start+14*step}.", 15),
    )


def inequalities(rng: Random) -> Problem:
    a, b, n = rng.randint(2, 8), rng.randint(3, 16), rng.randint(4, 17)
    return problem(
        f"An equipment hire costs ${b} upfront plus ${a} per hour. "
        f"The budget is ${b + a * n + a - 1}. Only whole hours can be booked.",
        algebra("Give the total cost for x hours in dollars.", f"{a}*x+{b}"),
        number("Find the maximum affordable whole number of hours.", n),
        number("Find the money left in dollars after booking the maximum hours.", a-1),
        number("How many hours can be booked if the budget increases by exactly $1?", n+1),
    )


def polygons(rng: Random) -> Problem:
    n = rng.choice((5, 6, 8, 9, 10, 12, 15))
    return problem(
        f"A regular polygon has {n} sides.",
        number("Find the sum of its interior angles in degrees.", (n-2)*180),
        number("Find one exterior angle in degrees.", 360//n),
        number("Find one interior angle in degrees.", 180-360//n),
        number("How many diagonals can be drawn from one vertex?", n-3),
    )


def similarity(rng: Random) -> Problem:
    a, b = rng.randint(3, 9), rng.randint(2, 5)
    return problem(
        f"Two similar solid models have corresponding edge lengths of {a} cm and {a*b} cm. The smaller has surface area 80 cm² and volume 100 cm³.",
        number("Find the linear scale factor from smaller to larger.", b),
        number("Find the surface area of the larger model in cm².", 80*b*b),
        number("Find the volume of the larger model in cm³.", 100*b**3),
        number("Find the ratio of the smaller volume to the larger volume as a fraction.", f"1/{b**3}"),
    )


def coordinates(rng: Random) -> Problem:
    a, b = rng.randint(2, 9), rng.randint(3, 12)
    return problem(
        f"A is ({a}, {b}) and B is ({a+8}, {b+6}) on a coordinate grid.",
        number("Find the x-coordinate of the midpoint of AB.", a+4),
        number("Find the gradient of AB.", "3/4"),
        number("Find the distance AB.", 10),
        algebra("Give y in terms of x for the line through A and B.", f"3*(x-{a})/4+{b}"),
    )

def budget(rng: Random) -> Problem:
    people = rng.randint(25, 38)
    fee = 10*rng.randint(4, 7)
    total_a = 5*people+fee
    total_b = 7*people
    return problem(
        f"A club needs one ticket each for {people} members. Venue A charges ${fee} booking plus $5 per ticket. Venue B has no booking fee and charges $7 per ticket. The budget is $320.",
        number("Find the total cost at venue A in dollars.", total_a),
        number("Find the total cost at venue B in dollars.", total_b),
        text("Which venue has the lower total cost? Enter A, B, or tie.", "A" if total_a < total_b else "B" if total_b < total_a else "tie"),
        number("Using the cheaper option, or either option if tied, how many dollars remain in the budget?", 320-min(total_a,total_b)),
        number("At how many members do the venues cost the same?", fee//2),
        number("Find the maximum number of tickets the club can afford at venue A.", (320-fee)//5),
    )


def quadratic(rng: Random) -> Problem:
    h, d = rng.randint(2, 8), rng.randint(2, 5)
    return problem(
        f"Let f(x) = x² − {2*h}x + ({h*h-d*d}).",
        number("Find the x-coordinate of the vertex.", h),
        number("Find the minimum value of f(x).", -d*d),
        number("Find the smaller root of f(x) = 0.", h-d),
        number("Find the larger root of f(x) = 0.", h+d),
        algebra("Write f(x) in completed square form.", f"(x-{h})^2-{d*d}"),
    )


def binomial(rng: Random) -> Problem:
    a, n = rng.randint(2, 8), rng.randint(3, 8)
    return problem(
        f"Consider the binomial (1 + {a}x)^{n}.",
        number("Find its constant term.", 1),
        number("Find the coefficient of x.", n*a),
        number("Find the coefficient of x².", n*(n-1)*a*a//2),
        number("Find the coefficient of x³.", n*(n-1)*(n-2)*a**3//6),
        number("Find the coefficient of the highest power of x.", a**n),
    )


def surds(rng: Random) -> Problem:
    n, d = rng.randint(2, 10), rng.choice((2, 3, 5, 7, 11))
    return problem(
        f"The positive number t is the square root of {n*n*d}. Write t = k√{d}, where k is an integer.",
        number("Find k.", n),
        number(f"Find the coefficient of √{d} in 3t.", 3*n),
        number("Find the exact value of t².", n*n*d),
        number(f"Write 1/t as a√{d} and give the rational coefficient a.", f"1/{n*d}"),
    )


def polynomials(rng: Random) -> Problem:
    a, b, c = rng.randint(1, 5), rng.randint(6, 12), rng.randint(1, 7)
    return problem(
        f"Let P(x) = x³ − {a+b}x² + {a*b+c}x − {a*c}.",
        number("Find the remainder when P(x) is divided by x.", -a*c),
        number(f"Find P({a}).", 0),
        algebra(f"Give the quotient when P(x) is divided by x − {a}.", f"x^2-{b}*x+{c}"),
        number(f"Find the remainder when P(x) is divided by x − {b}.", c*(b-a)),
    )


def logarithms(rng: Random) -> Problem:
    a, m = rng.randint(2, 6), rng.randint(3, 7)
    return problem(
        f"The exponential function is f(x) = {a}^x.",
        number(f"Find the value of f({m}).", a**m),
        number(f"Solve f(x) = {a**(m+1)}.", m+1),
        number(f"Find log base {a} of 1/{a**m}.", -m),
        number(f"Find log base {a} of {a**m} plus log base {a} of {a**(m-1)}.", 2*m-1),
    )


def trigonometry(rng: Random) -> Problem:
    n = rng.randint(2, 11)
    return problem(
        f"In degrees, solve {2*n} sin x = {n} over 0° ≤ x < 360°. Give the two solutions in increasing order.",
        number("Find the value of sin x.", "1/2"),
        number("Enter the smaller value of x in degrees.", 30),
        number("Enter the larger value of x in degrees.", 150),
        number("Find cos(2x), which has the same value at both solutions.", "1/2"),
    )


def derivative(rng: Random) -> Problem:
    a, h, c = rng.randint(2, 9), rng.randint(1, 7), rng.randint(1, 14)
    return problem(
        f"A curve has equation y = {a}x² − {2*a*h}x + {c}.",
        algebra("Find dy/dx in terms of x.", f"{2*a}*x-{2*a*h}"),
        number("Find the stationary point's x-coordinate.", h),
        number("Find the stationary point's y-coordinate.", c-a*h*h),
        number("Find the gradient at x = 0.", -2*a*h),
        algebra("Give y in terms of x for the tangent at x = 0.", f"-{2*a*h}*x+{c}"),
    )


def integral(rng: Random) -> Problem:
    a, b, n = rng.randint(1, 6), rng.randint(1, 8), rng.randint(2, 7)
    return problem(
        f"A rate is given by f(x) = {3*a}x² + {2*b}x for x ≥ 0.",
        algebra("Give an antiderivative F(x) with F(0) = 0.", f"{a}*x^3+{b}*x^2"),
        number(f"Find the integral of f(x) from 0 to {n}.", a*n**3+b*n**2),
        number(f"Find the mean value of f over the interval from 0 to {n}.", a*n**2+b*n),
        number(f"Find the area under the graph from x = 1 to x = {n}.", a*(n**3-1)+b*(n**2-1)),
    )


def coordinate(rng: Random) -> Problem:
    m, c, a = rng.randint(2, 7), rng.randint(1, 9), rng.randint(2, 9)
    return problem(
        f"Line L has equation y = {m}x + {c}. Point P is ({a}, {m*a+c}) on L.",
        number("Find the gradient of the line perpendicular to L.", f"-1/{m}"),
        algebra("Give the equation of the perpendicular through P in the form y = an expression in x.", f"-x/{m}+{m*a+c}+{a}/{m}"),
        number("Find the x-intercept of L.", f"-{c}/{m}"),
        number("Find the area of the triangle between L and the two axes.", f"{c*c}/{2*m}"),
    )


def bounds(rng: Random) -> Problem:
    n = rng.randint(2, 12)
    return problem(
        f"The quadratic inequality (x − {n})(x + {n+1}) ≤ 0 defines an interval.",
        number("Enter the lower endpoint.", -n-1),
        number("Enter the upper endpoint.", n),
        number("Find the number of integers in the interval.", 2*n+2),
        number("Find the midpoint of the interval.", "-1/2"),
    )


def partial_fractions(rng: Random) -> Problem:
    a, b, c = rng.randint(1, 6), rng.randint(2, 7), rng.randint(3, 12)
    return problem(
        f"The fraction ({a+b}x + {a*c+b})/((x + 1)(x + {c})) is written A/(x + 1) + B/(x + {c}).",
        number("Find A.", a),
        number("Find B.", b),
        number("Evaluate the original fraction at x = 0.", f"({a*c+b})/{c}"),
        algebra("Give the numerator in x if both fractions are combined over the given denominator.", f"{a+b}*x+{a*c+b}"),
    )


def plane_geometry(rng: Random) -> Problem:
    a, b = rng.randint(4, 13), rng.randint(5, 17)
    return problem(
        f"In triangle ABC, M and N are the midpoints of AB and AC respectively. AB = {2*a} cm, BC = {2*b} cm, and triangle ABC has area 96 cm².",
        number("Find AM in centimetres.", a),
        text("Which test proves that triangles AMN and ABC are similar? Enter SSS, SAS, or AA. Use the common angle at A and the two given midpoint ratios.", "SAS"),
        number("Find MN in centimetres.", b),
        number("Find the area of triangle AMN in square centimetres.", 24),
    )


MATH: dict[str, tuple[Factory, ...]] = {
    "e-math": (ratio, price, speed, linear, rectangle, ramp, chance, statistics, sets, matrices, circle, vectors,
               prime_factors, sequence, inequalities, polygons, similarity, coordinates),
    "a-math": (quadratic, binomial, surds, polynomials, logarithms, trigonometry, derivative, integral,
               coordinate, bounds, partial_fractions, plane_geometry),
}
