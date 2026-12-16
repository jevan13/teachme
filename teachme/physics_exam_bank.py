"""Original, checked questions for a full G3 Physics multiple-choice practice paper."""

from collections.abc import Callable
from dataclasses import dataclass
from random import Random, SystemRandom


@dataclass(frozen=True)
class BankQuestion:
    chapter: str
    difficulty: str
    prompt: str
    correct: str
    distractors: tuple[str, str, str]
    explanation: str


@dataclass(frozen=True)
class NumericTemplate:
    chapter: str
    prompt: str
    values: tuple[tuple[int, ...], ...]
    unit: str
    calculate: Callable[..., tuple[float, float, float, float]]
    method: str

    def generate(self, rng: Random) -> BankQuestion:
        numbers = [rng.choice(choices) for choices in self.values]
        correct, *distractors = self.calculate(*numbers)
        number_text = tuple(f"{value:g} {self.unit}".strip() for value in (correct, *distractors))
        if len(set(number_text)) != 4:
            raise ValueError("The question template produced duplicate options.")
        return BankQuestion(
            self.chapter, "application", self.prompt.format(*numbers), number_text[0], number_text[1:],
            f"{self.method} The result is {number_text[0]}.",
        )


CONCEPT_QUESTIONS = (
    BankQuestion("01", "foundation", "Which instrument is most suitable for measuring the diameter of a narrow wire?",
                 "Micrometer screw gauge", ("Measuring cylinder", "Stopwatch", "Metre rule"),
                 "A micrometer can resolve small diameters more precisely than a metre rule."),
    BankQuestion("02", "foundation", "What does the gradient of a displacement-time graph represent?",
                 "Velocity", ("Displacement", "Acceleration", "Momentum"),
                 "Gradient is change in displacement per unit time, which is velocity."),
    BankQuestion("03", "foundation", "A puck travels in a straight line at constant velocity. What is its resultant force?",
                 "Zero", ("Equal to its weight", "Increasing with time", "In the direction of motion"),
                 "Constant velocity means zero acceleration, so the resultant force is zero."),
    BankQuestion("04", "foundation", "Which distance is used when calculating the moment of a force about a pivot?",
                 "Perpendicular distance from the pivot to the line of action",
                 ("Distance from the pivot to the object's centre", "Length of the force arrow",
                  "Distance from the pivot along the line of action"),
                 "Moment is force multiplied by the perpendicular distance to its line of action."),
    BankQuestion("05", "foundation", "Why does a sharp knife cut more easily than a blunt one at the same applied force?",
                 "Its smaller contact area produces greater pressure.",
                 ("It produces a smaller pressure.", "Its mass increases during cutting.", "Its area increases the force."),
                 "Pressure is force divided by contact area."),
    BankQuestion("06", "foundation", "A book falls freely. Which store increases as it speeds up?",
                 "Kinetic energy", ("Gravitational potential energy", "Chemical energy", "Elastic potential energy"),
                 "Gravitational potential energy is transferred to kinetic energy."),
    BankQuestion("07", "foundation", "What causes the pressure of a gas on the walls of a sealed container?",
                 "Collisions of gas particles with the walls",
                 ("The gas particles sticking to the walls", "The gas particles growing larger", "The walls emitting particles"),
                 "The particles exert a force on the walls when their momentum changes during collisions."),
    BankQuestion("08", "foundation", "Which method of thermal energy transfer can occur through a vacuum?",
                 "Radiation", ("Conduction", "Convection", "Diffusion"),
                 "Thermal radiation travels as electromagnetic waves and can cross a vacuum."),
    BankQuestion("09", "foundation", "Which quantity measures the energy needed to raise the temperature of 1 kg of a substance by 1 K?",
                 "Specific heat capacity", ("Specific latent heat", "Thermal conductivity", "Density"),
                 "Specific heat capacity is the thermal energy needed per kilogram per kelvin."),
    BankQuestion("10", "foundation", "What is transferred by a progressive wave as it moves through a medium?",
                 "Energy", ("The particles of the medium as a whole", "Mass of the source", "The entire medium"),
                 "The particles oscillate around equilibrium while energy travels with the wave."),
    BankQuestion("11", "foundation", "Which electromagnetic wave has a higher frequency than visible light?",
                 "Ultraviolet", ("Infrared", "Microwaves", "Radio waves"),
                 "Ultraviolet lies just beyond the high-frequency end of the visible spectrum."),
    BankQuestion("12", "foundation", "A ray enters glass from air at an angle to the normal and slows down. Which way does it bend?",
                 "Towards the normal", ("Away from the normal", "Along the surface", "Back into the air"),
                 "A ray bends towards the normal when it enters a medium in which it travels more slowly."),
    BankQuestion("13", "foundation", "A plastic rod is rubbed and becomes negatively charged. What moved onto the rod?",
                 "Electrons", ("Protons", "Neutrons", "Positive nuclei"),
                 "An object gains a net negative charge when it gains electrons."),
    BankQuestion("14", "foundation", "Electric current is the rate of flow of which quantity?",
                 "Charge", ("Energy", "Resistance", "Potential difference"),
                 "Current is charge passing a point per unit time."),
    BankQuestion("15", "foundation", "Two resistors are connected in series without any branches. Which quantity is the same through each?",
                 "Current", ("Potential difference for all resistor values", "Resistance", "Power dissipated"),
                 "A series circuit has one path, so the same current flows through each component."),
    BankQuestion("16", "foundation", "What is the purpose of the earth wire in a metal-cased appliance?",
                 "It provides a low-resistance path for fault current.",
                 ("It carries the normal operating current back to the supply.", "It increases appliance voltage.",
                  "It switches off the appliance during normal operation."),
                 "A low-resistance fault path helps a protective device disconnect the supply."),
    BankQuestion("17", "foundation", "Outside a bar magnet, which direction do the magnetic field lines follow?",
                 "From the north pole to the south pole", ("From south to north", "From the centre to both poles",
                  "In one straight line across all positions"),
                 "Outside the magnet, field lines are drawn from north to south."),
    BankQuestion("18", "foundation", "Which change can make a simple electromagnet stronger?",
                 "Increase the current through its coil.", ("Replace its iron core with plastic.", "Remove turns from the coil.",
                  "Disconnect the supply."),
                 "A greater coil current produces a stronger magnetic field."),
    BankQuestion("19", "foundation", "What is required to induce an electromotive force in a coil?",
                 "A change in magnetic flux through the coil", ("A constant magnetic flux through the coil",
                  "An open switch unconnected to the coil", "A fixed electric charge on the coil"),
                 "An emf is induced when the magnetic flux linking the coil changes."),
    BankQuestion("20", "foundation", "What is the half-life of a radioactive sample?",
                 "The time for its activity to fall to half its initial value",
                 ("The time for every nucleus to decay", "The time for its mass to double", "One half of the age of the sample"),
                 "The activity halves in one half-life if background count is accounted for."),
    BankQuestion("01", "foundation", "A micrometer reads 0.04 mm when its jaws are closed. How should you correct later readings?",
                 "Subtract 0.04 mm", ("Add 0.04 mm", "Multiply by 0.04", "Divide by 0.04"),
                 "A positive zero error offsets each reading by 0.04 mm, so subtract it."),
    BankQuestion("02", "foundation", "Which quantity is given by the area under a speed-time graph?",
                 "Distance travelled", ("Acceleration", "Average speed", "Rate of change of acceleration"),
                 "Multiplying speed by time gives a distance. The area sums this over the interval."),
    BankQuestion("03", "foundation", "A person pushes horizontally on a wall. Where does the reaction force from the wall act?",
                 "On the person", ("On the wall", "At the centre of Earth", "On both the person and wall as a single force"),
                 "Newton's third-law forces act on different bodies. The force from the wall acts on the person."),
    BankQuestion("05", "foundation", "In stationary freshwater of uniform density, what happens to pressure as depth increases?",
                 "It increases.", ("It decreases.", "It stays the same.", "It falls to zero below the surface."),
                 "A greater depth means a taller column of water above the point and therefore greater pressure."),
    BankQuestion("06", "foundation", "A moving block slows down on a rough floor. Where does much of its kinetic energy go?",
                 "Into the thermal energy of the block and floor", ("Into a growing gravitational energy store",
                  "Into a chemical energy store in the floor", "Out of existence"),
                 "Friction transfers kinetic energy to the thermal energy stores of the contact surfaces."),
    BankQuestion("08", "foundation", "Why does warmer water generally rise above cooler water in a convection current?",
                 "The warmer water is less dense.", ("The warmer water has no mass.", "The warmer water is more dense.",
                  "The warmer water stops moving."),
                 "Heating usually makes the water expand and lowers its density."),
    BankQuestion("10", "foundation", "In which environment can sound from a ringing bell not reach a listener through that environment?",
                 "A vacuum", ("Air", "Water", "Steel"),
                 "A sound wave requires matter to transfer vibrations."),
    BankQuestion("12", "foundation", "What image is formed by a plane mirror when you stand in front of it?",
                 "An upright virtual image the same size as you", ("An inverted real image the same size as you",
                  "An enlarged real image", "A smaller inverted virtual image"),
                 "A plane mirror forms an upright virtual image with unit magnification."),
    BankQuestion("13", "foundation", "Two nearby balls both carry positive charge. How do they interact electrostatically?",
                 "They repel.", ("They attract.", "They exert no forces.", "Each exerts a force only when the other moves."),
                 "Charges of the same sign repel."),
    BankQuestion("16", "foundation", "How does a correctly rated fuse help protect an appliance?",
                 "It melts and breaks the circuit if excessive current flows.",
                 ("It warms the appliance during normal use.", "It increases the supply voltage when current rises.",
                  "It keeps an overloaded circuit closed."),
                 "Excessive current heats the fuse wire until it melts and opens the circuit."),
    BankQuestion("19", "foundation", "A magnet is pushed into a coil. What change tends to increase the magnitude of the induced emf?",
                 "Move the magnet faster.", ("Hold the magnet stationary inside the coil.", "Stop the magnet just outside.",
                  "Move the magnet more slowly along the same path."),
                 "A faster change of magnetic flux linkage produces a greater induced emf."),
    BankQuestion("20", "foundation", "Which nuclear radiation is most readily stopped by a thin sheet of paper?",
                 "Alpha", ("Beta", "Gamma", "All three to the same extent"),
                 "Alpha radiation has the shortest range and is stopped by paper."),
)

TEMPLATES = (
    NumericTemplate("02", "A cyclist has a displacement of {0} m east in {1} s. What is the magnitude of the average velocity?",
                    ((48, 72, 96), (6, 8, 12)), "m/s",
                    lambda d, t: (d/t, t/d, d*t, d-t),
                    "Divide displacement by elapsed time."),
    NumericTemplate("02", "A runner travels {0} m east, then {1} m west, in {2} s. What is the magnitude of the average velocity?",
                    ((60, 84, 96), (12, 24), (6, 12)), "m/s",
                    lambda a, b, t: ((a-b)/t, (a+b)/t, a/t, b/t),
                    "Treat east as positive and divide the net displacement by the total time."),
    NumericTemplate("02", "A trolley starts from rest and reaches {0} m/s in {1} s. What is its average acceleration?",
                    ((12, 18, 24), (3, 4, 6)), "m/s²",
                    lambda v, t: (v/t, v*t, v+t, v-t),
                    "Divide the change in velocity by elapsed time."),
    NumericTemplate("02", "A train maintains a velocity of {0} m/s for {1} s. What distance does it travel?",
                    ((12, 15, 18), (4, 5, 6)), "m",
                    lambda v, t: (v*t, v+t, v/t, v-t),
                    "Multiply constant speed by elapsed time."),
    NumericTemplate("03", "A {0} kg trolley accelerates at {1} m/s². What is the resultant force?",
                    ((5, 7, 9), (2, 3)), "N", lambda m,a:(m*a,m+a,m/a,m-a),
                    "The resultant force equals mass multiplied by acceleration."),
    NumericTemplate("03", "A {0} kg cart travels at {1} m/s. What is the magnitude of its momentum?",
                    ((5, 6, 8), (2, 3)), "kg m/s", lambda m,v:(m*v,m+v,m/v,m-v),
                    "Momentum equals mass multiplied by velocity."),
    NumericTemplate("04", "A perpendicular force of {0} N acts {1} m from a pivot. What is the moment of the force?",
                    ((12, 15, 18), (2, 3)), "N m", lambda f,d:(f*d,f/d,f+d,f-d),
                    "Multiply force by the perpendicular distance from the pivot."),
    NumericTemplate("05", "A force of {0} N acts normally on an area of {1} m². What pressure does it exert?",
                    ((60, 84, 96), (3, 4, 6)), "Pa", lambda f,a:(f/a,f*a,f-a,a/f),
                    "Divide the normal force by the area."),
    NumericTemplate("06", "A {0} kg object is lifted {1} m. Take the gravitational field strength as 10 N/kg. What is the gain in gravitational potential energy?",
                    ((2, 3), (4, 5, 6)), "J", lambda m,h:(10*m*h,m*h,10*m,10*h),
                    "Multiply mass, gravitational field strength and height gained."),
    NumericTemplate("06", "A motor transfers {0} J of energy in {1} s. What is its average power?",
                    ((120, 180, 240), (4, 5, 6)), "W", lambda e,t:(e/t,e*t,e-t,e+t),
                    "Divide the transferred energy by elapsed time."),
    NumericTemplate("09", "A heater transfers {0} J to a 1 kg block and raises its temperature by {1} K. Neglect losses. Find its specific heat capacity.",
                    ((800, 1200, 1600), (4, 5, 8)), "J/(kg K)", lambda q,t:(q/t,q*t,q-q/t,q+t),
                    "Divide the energy transferred by the mass and temperature rise."),
    NumericTemplate("10", "A wave has a frequency of {0} Hz and wavelength {1} m. What is its speed?",
                    ((8, 12, 16), (2, 3)), "m/s", lambda f,w:(f*w,f/w,f+w,f-w),
                    "Wave speed equals frequency multiplied by wavelength."),
    NumericTemplate("10", "A source completes {0} oscillations in {1} s. What is its frequency?",
                    ((60, 90, 120), (4, 5, 6)), "Hz", lambda n,t:(n/t,n*t,t/n,n-t),
                    "Divide the number of oscillations by the elapsed time."),
    NumericTemplate("12", "A plane mirror reflects a ray whose angle of incidence is {0}°. What is its angle of reflection measured from the normal?",
                    ((20, 25, 30, 35),), "°", lambda a:(a,90-a,90+a,180-a),
                    "The law of reflection gives an equal angle of incidence and reflection."),
    NumericTemplate("14", "A steady current of {0} A flows for {1} s. What charge passes a point in the circuit?",
                    ((2, 3), (5, 6, 8)), "C", lambda i,t:(i*t,t/i,i+t,t-i),
                    "Multiply the current by elapsed time."),
    NumericTemplate("14", "A current of {0} A flows through a resistor when the potential difference is {1} V. What is its resistance?",
                    ((2, 3), (18, 24)), "Ω", lambda i,v:(v/i,i*v,v-i,i/v),
                    "Divide potential difference by current."),
    NumericTemplate("15", "A {0} Ω resistor and a {1} Ω resistor are in series. What is their combined resistance?",
                    ((3, 4), (7, 8)), "Ω", lambda a,b:(a+b,b-a,a*b,(a*b)/(a+b)),
                    "Add the resistances in series."),
    NumericTemplate("15", "Two identical {0} Ω resistors are connected in parallel. What is their combined resistance?",
                    ((6, 8, 10, 12),), "Ω", lambda r:(r/2,r,2*r,1/r),
                    "Two equal resistances in parallel have half the resistance of either resistor."),
    NumericTemplate("16", "A {0} V device draws a steady current of {1} A. What is its electrical power?",
                    ((12, 24), (2, 3)), "W", lambda v,i:(v*i,v/i,v-i,v+i),
                    "Multiply the potential difference by the current."),
    NumericTemplate("20", "A sample initially has an activity of {0} Bq. After two half-lives, what is its activity?",
                    ((160, 240, 320, 480),), "Bq", lambda a:(a/4,a/2,a/8,a),
                    "The activity halves twice, leaving one quarter of its initial value."),
)


def physics_paper_questions(rng: Random | None = None) -> list[BankQuestion]:
    """Mix conceptual and application questions across the written syllabus."""
    rng = rng if rng is not None else SystemRandom()
    concepts: dict[str, list[BankQuestion]] = {}
    for question in CONCEPT_QUESTIONS:
        concepts.setdefault(question.chapter, []).append(question)
    questions = [
        *(rng.choice(items) for items in concepts.values()),
        *(template.generate(rng) for template in TEMPLATES),
    ]
    rng.shuffle(questions)
    return questions

