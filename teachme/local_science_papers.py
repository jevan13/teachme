"""Original structured questions and investigations for the local Science Paper 2 banks."""

from random import Random

from teachme.local_exam_rubrics import Problem, explain, number, problem, text


def physics_motion(rng: Random) -> Problem:
    a, t = rng.randint(2, 6), rng.randint(3, 9)
    return problem(
        f"A trolley starts from rest and accelerates uniformly at {a} m/s² for {t} s.",
        number("Find its final speed in m/s.", a*t),
        number("Find its mean speed in m/s.", f"{a*t}/2"),
        number("Find its displacement in metres.", f"{a*t*t}/2"),
        number("If the trolley has mass 2 kg, find the resultant force in newtons.", 2*a),
    )


def physics_circuit(rng: Random) -> Problem:
    a, b = rng.randint(2, 5), rng.randint(6, 9)
    return problem(
        f"A {a} Ω resistor and a {b} Ω resistor are connected in series to an ideal supply of {2*(a+b)} V.",
        number("Find the total resistance in ohms.", a+b),
        number("Find the current in amperes.", 2),
        number(f"Find the potential difference across the {a} Ω resistor in volts.", 2*a),
        number(f"Find the power dissipated in the {b} Ω resistor in watts.", 4*b),
    )


def physics_data(rng: Random) -> Problem:
    factor = rng.randint(2, 6)
    h = factor*100
    return problem(
        f"A heater warms a well-stirred liquid. It supplies {h} W, all transferred to the liquid.\n"
        f"Time (s):       0 | 20 | 40 | 60\nTemperature (°C): 18 | 22 | 26 | 30",
        number("Find the temperature increase over the first 40 s in °C.", 8),
        number("Find the mean rate of temperature increase in °C/s.", "1/5"),
        number("Find the energy supplied in the first 60 s in joules.", h*60),
        number("The liquid has mass 1 kg. Find its specific heat capacity in J/(kg·°C).", h*5),
        number("At the same rate, predict the temperature after 80 s in °C.", 34),
    )


def chemistry_amount(rng: Random) -> Problem:
    n = rng.randint(2, 8)
    return problem(
        f"A sample contains {4*n} g of sodium hydroxide, NaOH. Its molar mass is 40 g/mol. It is dissolved to make 500 cm³ of solution.",
        number("Find the amount of NaOH in moles.", f"{n}/10"),
        number("Convert the solution volume to dm³.", "1/2"),
        number("Find the NaOH concentration in mol/dm³.", f"{n}/5"),
        number("Find the amount of NaOH in a 100 cm³ sample of the solution in moles.", f"{n}/50"),
    )


def chemistry_data(rng: Random) -> Problem:
    v = rng.randint(3, 9)
    return problem(
        f"A student records the volume of carbon dioxide from excess acid reacting with calcium carbonate chips.\n"
        f"Time (s):            0 | 10 | 20 | 30 | 40\nGas volume (cm³):    0 | {5*v} | {8*v} | {9*v} | {9*v}",
        number("Find the gas volume at 20 s in cm³.", 8*v),
        number("Find the mean rate over the first 10 s in cm³/s.", f"{v}/2"),
        number("Find the gas produced from 20 s to 30 s in cm³.", v),
        text("Which reactant was limiting when gas production stopped? Name the substance.", "calcium carbonate", "CaCO3"),
        explain("Why does crushing an identical mass of chips increase the initial rate?", 
                "The surface area increases, so there are more frequent collisions.",
                ("greater surface area", "larger surface area", "more surface area", "surface area increases"),
                ("more frequent collisions", "higher collision frequency", "more collisions per second")),
    )


def biology_data(rng: Random) -> Problem:
    v = rng.randint(6, 14)
    return problem(
        f"A student moves a lamp away from an aquatic plant and counts the bubbles released each minute. Other conditions are controlled.\n"
        f"Distance (cm):        10 | 20 | 30 | 40\nBubbles per minute:   {4*v} | {2*v} | {v} | {v}",
        number("How many bubbles per minute are counted at 20 cm?", 2*v),
        number("Find the percentage decrease between 10 cm and 20 cm.", 50),
        number("At the observed rate, how many bubbles are expected in three minutes at 30 cm?", 3*v),
        text("Name the gas released by photosynthesis in these bubbles.", "oxygen", "O2"),
        explain("Why should the water temperature be controlled?", 
                "Temperature affects the rate of photosynthesis, so changing it would confound the test.",
                ("temperature", "heat"), ("affects photosynthesis", "affects the rate", "affects enzyme activity", "changes the rate")),
    )


def biology_pulse(rng: Random) -> Problem:
    rest, change = rng.randint(64, 78), rng.randint(28, 55)
    return problem(
        f"A student's pulse is {rest} beats/min at rest and {rest+change} beats/min during a steady exercise period.",
        number("Find the increase in beats per minute.", change),
        number("Find the total beats during two minutes of steady exercise.", 2*(rest+change)),
        text("Name the chamber that pumps oxygenated blood into the aorta.", "left ventricle", "the left ventricle"),
        explain("Why do active muscles need more oxygen?", "They respire aerobically faster to release more energy.",
                ("aerobic respiration", "respire aerobically"), ("more energy", "more atp")),
    )


PHYSICS = (
    problem("A stone has mass 180 g. The water reading rises from 40 cm³ to 100 cm³ when the stone is fully submerged.",
            number("Find its volume in cm³.", 60), number("Find its density in g/cm³.", 3),
            number("Convert its density to kg/m³.", 3000),
            text("Name the measuring instrument that can give the two water volume readings.", "measuring cylinder", "graduated cylinder")),
    problem("A worker uses a lever. The load is 240 N and is 0.25 m from the pivot. The effort is applied perpendicular to the lever, 0.75 m on the opposite side.",
            number("Find the moment of the load in N·m.", 60),
            number("Find the effort for rotational equilibrium in newtons.", 80),
            number("If the effort could act 1.2 m from the pivot, what force would balance the load in newtons?", 50)),
    problem("A 120 N box rests on a floor on a face that is 0.20 m wide and 0.30 m long.",
            number("Find the face area in m².", "0.06"), number("Find the pressure on the floor in Pa.", 2000),
            number("When it rests on a 0.04 m² face instead, find the new pressure in Pa.", 3000),
            text("For fixed force, does pressure increase or decrease when contact area increases?", "decrease", "decreases", "it decreases")),
    problem("A 5 kg load is lifted 4 m vertically in 2 s at constant speed. Use g = 10 N/kg.",
            number("Find the weight in newtons.", 50), number("Find the energy gained in joules.", 200),
            number("Find the useful power in watts.", 100),
            number("If input power is 250 W, find the efficiency as a percentage.", 40)),
    problem("A sound source emits waves of frequency 500 Hz and wavelength 0.68 m in air.",
            number("Find the wave speed in m/s.", 340), number("Find the period in seconds.", "0.002"),
            text("State whether a sound wave in air is longitudinal or transverse.", "longitudinal", "longitudinal wave"),
            number("An echo arrives 0.20 s after a pulse. Find the reflector distance in metres.", 34)),
    problem("A laser beam in air strikes glass at 40° to the normal. Its angle of refraction is 25°.",
            number("Find the angle of incidence in degrees.", 40),
            number("Find the angle between the incident ray and the glass surface in degrees.", 50),
            number("Find the refractive index of the glass to two decimal places.", "1.52", tolerance=0.005),
            text("Does the light speed increase or decrease on entering the glass?", "decrease", "decreases", "it decreases")),
)

PHYSICS_EXTENDED = (
    problem("A sample's corrected count rate falls from 160 to 20 counts per minute in 18 h. The steady background is 7 counts per minute.",
            number("Find the original measured rate including background.", 167),
            number("Find the number of half-lives that elapsed.", 3),
            number("Find the half-life in hours.", 6),
            number("Predict the measured rate after a further 12 h, including the background.", 12),
            explain("Why is background subtracted when determining the sample's half-life?",
                    "The detector also counts radiation from the surroundings, which is not due to the sample.",
                    ("background", "surroundings", "other sources"), ("detector", "counted", "counts"))),
    problem("An ideal transformer has 800 primary turns and 200 secondary turns. The primary is connected to a 240 V AC supply. The secondary current is 2 A.",
            number("Find the primary-to-secondary turns ratio as a single number.", 4),
            number("Find the secondary voltage in volts.", 60),
            number("Find the output power in watts.", 120),
            number("Find the primary current in amperes.", "1/2"),
            text("What kind of current is required in the primary for continuous operation? Enter AC or DC.", "AC", "alternating current")),
)

CHEMISTRY = (
    problem("A beaker contains a mixture of sand, dissolved sodium chloride and water.",
            text("Name the method to separate the sand from the salt solution.", "filtration", "filtering"),
            text("Name the material remaining on the filter paper.", "sand"),
            text("Name the method to obtain pure liquid water from the salt solution.", "simple distillation", "distillation"),
            text("Which substance remains in the flask once all water has been driven off?", "sodium chloride", "NaCl", "salt")),
    problem("A neutral chlorine-37 atom has proton number 17. The atom gains one electron.",
            number("Give the number of protons in the atom.", 17),
            number("Give the number of neutrons in the atom.", 20),
            number("Give the number of electrons in the ion.", 18),
            number("Give the charge number of the ion.", -1)),
    problem("Magnesium ribbon burns in oxygen to form magnesium oxide.",
            text("Name the type of bonding in solid magnesium oxide.", "ionic", "ionic bonding", "ionic bond"),
            number("How many electrons does each magnesium atom lose?", 2),
            number("Give the charge number of the oxide ion.", -2),
            text("Give the formula of magnesium oxide.", "MgO")),
    problem("25.0 cm³ of 0.20 mol/dm³ hydrochloric acid is exactly neutralised by 25.0 cm³ of sodium hydroxide.",
            number("Find the amount of hydrochloric acid in moles.", "0.005"),
            number("Find the concentration of the sodium hydroxide in mol/dm³.", "0.20"),
            text("Name the salt formed.", "sodium chloride", "NaCl"),
            number("State the approximate pH at equivalence when measured at 25 °C.", 7)),
    problem("A few drops of aqueous sodium hydroxide produce a pale blue precipitate when added to a copper(II) sulfate solution.",
            text("Name the cation identified by this test.", "copper(II) ion", "copper ii ion", "copper(ii)", "copper 2 ion"),
            text("Name the precipitate.", "copper(ii) hydroxide", "copper hydroxide", "Cu(OH)2"),
            text("Is the precipitate soluble or insoluble in excess aqueous sodium hydroxide?", "insoluble", "it is insoluble"),
            text("Name a test reagent for sulfate ions after acidifying a fresh portion with dilute nitric acid.", "barium nitrate", "aqueous barium nitrate", "barium chloride", "barium nitrate solution")),
    problem("Zinc metal is added to aqueous copper(II) sulfate. A reddish-brown solid forms.",
            text("Name the reddish-brown solid.", "copper", "Cu", "copper metal"),
            text("Which metal is more reactive?", "zinc", "Zn"),
            text("Is zinc oxidised or reduced?", "oxidised", "oxidized", "oxidation"),
            number("How many electrons are transferred per zinc atom reacting?", 2)),
    problem("An alcohol with molecular formula C₂H₆O is burned completely in excess oxygen.",
            text("Name the alcohol.", "ethanol"),
            text("Name the carbon-containing product of complete combustion.", "carbon dioxide", "CO2"),
            number("Find the number of moles of oxygen needed per mole of the alcohol.", 3),
            number("Find the number of moles of water generated per mole of the alcohol.", 3)),
)

CHEMISTRY_EXTENDED = (
    problem("A fuel reaction has total bond energies of 1,370 kJ/mol for bonds broken and 1,920 kJ/mol for bonds formed, per mole of fuel.",
            number("Give the energy change in kJ/mol with its sign.", -550),
            text("Classify the reaction as exothermic or endothermic.", "exothermic", "exothermic reaction"),
            number("How many kJ are transferred to the surroundings for 0.20 mol of fuel?", 110),
            text("Which is larger in this reaction, the energy absorbed or released? Enter absorbed or released.", "released", "energy released"),
            explain("Why does a catalyst increase reaction rate?",
                    "It provides an alternative reaction pathway with a lower activation energy.",
                    ("lower activation energy", "reduces activation energy", "lowers the activation energy", "lowers activation energy"))),
    problem("A catalytic converter removes carbon monoxide and nitrogen monoxide from vehicle exhaust. The idealised reaction is 2CO + 2NO → 2CO₂ + N₂.",
            number("Find the moles of NO needed for 5 mol of CO.", 5),
            number("Find the moles of N₂ produced from 5 mol of NO with excess CO.", "5/2"),
            number("Give the oxidation number of carbon in carbon dioxide.", 4),
            text("Is carbon monoxide oxidised or reduced in this reaction?", "oxidised", "oxidized"),
            text("Name the component in the converter that speeds up the reaction and is regenerated.", "catalyst", "the catalyst", "metal catalyst")),
)

BIOLOGY = (
    problem("In a micrograph a cell is 30 mm across. The micrograph has a magnification of ×600.",
            number("Find the actual size in millimetres.", "0.05"),
            number("Find the actual size in micrometres.", 50),
            text("Name the organelle that carries out most aerobic respiration.", "mitochondrion", "mitochondria"),
            text("Name the structure that contains most of the genetic material in this cell.", "nucleus", "the nucleus")),
    problem("A potato cylinder is initially 5.0 g. After an hour in a concentrated sucrose solution its mass is 4.0 g.",
            number("Find the mass lost in grams.", 1),
            number("Find the percentage decrease in mass.", 20),
            text("Name the process that moved water across cell membranes.", "osmosis"),
            text("Which had a higher water potential at first? Enter potato or sucrose solution.", "potato", "potato cells", "the potato")),
    problem("A student tests for starch and reducing sugars in a food sample.",
            text("Name the reagent used for starch.", "iodine solution", "iodine", "iodine in potassium iodide"),
            text("Enter the characteristic positive colour for starch.", "blue black", "blue-black"),
            text("Name the reagent used for reducing sugar.", "Benedict's solution", "Benedict solution", "Benedict's reagent", "Benedicts solution"),
            text("Name the condition applied after mixing a food extract with the reducing sugar reagent.", "heat", "heating", "hot water bath", "heat in a water bath", "boiling water bath")),
    problem("A meal contains starch, proteins and fats. Digestive enzymes break them down before absorption.",
            text("Name the enzyme in saliva that begins starch digestion.", "amylase", "salivary amylase"),
            text("State the main end-products of protein digestion.", "amino acids", "amino acid"),
            text("Name the substance that emulsifies fats in the small intestine.", "bile", "bile salts"),
            text("Name the structures lining the small intestine that increase absorptive surface area.", "villi", "intestinal villi", "villus")),
    problem("After strenuous exercise, a runner continues breathing faster than at rest.",
            text("Name the substance formed by anaerobic respiration in human muscle.", "lactic acid", "lactate"),
            text("Name the blood pigment that carries oxygen.", "haemoglobin", "hemoglobin"),
            text("Name the structures in the lungs where most gas exchange occurs.", "alveoli", "alveolus", "air sacs"),
            explain("Why does a large alveolar surface area help gas exchange?",
                    "A larger surface area increases the rate of diffusion.",
                    ("diffusion", "diffuse"), ("faster", "higher rate", "increases the rate", "increased rate"))),
    problem("Blood passes through a kidney. Useful substances are selectively reabsorbed after filtration.",
            text("Name the functional unit of the kidney.", "nephron", "the nephron"),
            text("Name the capillary knot where ultrafiltration occurs.", "glomerulus", "the glomerulus"),
            text("Name the main nitrogenous waste in human urine.", "urea"),
            text("Name the hormone that increases water reabsorption in the collecting ducts.", "ADH", "antidiuretic hormone", "anti-diuretic hormone")),
    problem("Two pea plants are heterozygous at one locus (Tt). T causes tall stems and is fully dominant over t.",
            text("Give the genotype of a short plant. Use upper and lower case to distinguish the alleles.", "tt", case_sensitive=True),
            number("Find the probability that a randomly chosen offspring is heterozygous.", "1/2"),
            number("Give the expected number of short plants among 120 offspring.", 30),
            number("State the probability of a tall plant as a fraction.", "3/4")),
)

BIOLOGY_EXTENDED = (
    problem("A person becomes too hot during exercise. The temperature control system works to return body temperature toward its normal value.",
            text("Name the part of the brain that coordinates temperature control.", "hypothalamus", "the hypothalamus"),
            text("What term describes the widening of skin arterioles?", "vasodilation", "vasodilatation"),
            text("Name the process by which sweat cools the skin.", "evaporation", "evaporating", "evaporation of sweat"),
            explain("How does more blood flowing near the skin surface help?",
                    "More heat is transferred from the skin to the surroundings.",
                    ("heat", "thermal energy"), ("lost", "transferred", "radiated", "heat loss"), ("surroundings", "environment", "air")),
            text("What type of feedback returns temperature toward its normal level?", "negative feedback")),
    problem("A flowering plant absorbs water from moist soil and moves it to its leaves. Sucrose made in leaves can then move to roots.",
            text("Name the tissue that carries water to the leaves.", "xylem", "xylem vessels", "xylem vessel"),
            text("Name the tissue that carries sucrose to the roots.", "phloem", "phloem sieve tubes"),
            text("Name the pores through which most leaf water vapour escapes.", "stomata", "stoma"),
            text("Give the term for water vapour loss from the aerial parts of a plant.", "transpiration"),
            explain("How do root hairs help water uptake?", "They increase the surface area available for water absorption.",
                    ("more surface area", "larger surface area", "increased surface area", "greater surface area", "increase the surface area"),
                    ("absorption", "uptake", "absorb"))),
    problem("A vaccinated individual later encounters the same pathogen. The first and second immune responses can differ.",
            text("Name the foreign molecules that trigger an immune response.", "antigens", "antigen"),
            text("Name the proteins that bind specifically to these molecules.", "antibodies", "antibody"),
            text("Name the long-lived cells that help produce a faster response on re-exposure.", "memory cells", "memory lymphocytes", "memory b cells", "memory b lymphocytes"),
            text("Is the secondary antibody response generally faster or slower?", "faster", "it is faster"),
            explain("Why do antibiotics generally fail to treat a viral infection?",
                    "They target structures or processes in bacteria that viruses lack.",
                    ("bacteria", "bacterial"), ("target", "targets", "act on", "affect"), ("viruses", "virus"))),
)


def science_written(subject: str, rng: Random) -> list[Problem]:
    if subject == "physics":
        structured = [*PHYSICS, physics_motion(rng), physics_circuit(rng)]
        data, extended = physics_data(rng), list(PHYSICS_EXTENDED)
    elif subject == "chemistry":
        structured = [*CHEMISTRY, chemistry_amount(rng)]
        data, extended = chemistry_data(rng), list(CHEMISTRY_EXTENDED)
    elif subject == "biology":
        structured = [*BIOLOGY, biology_pulse(rng)]
        data, extended = biology_data(rng), list(BIOLOGY_EXTENDED)
    else:
        raise ValueError(f"Unsupported written science subject: {subject}")
    rng.shuffle(structured)
    rng.shuffle(extended)
    if subject == "biology":
        structured = [*structured[:7], extended.pop()]
    return [*structured, data, *extended]
