"""Original Chemistry and Biology questions for local G3 multiple-choice papers."""

from random import Random

from teachme.physics_exam_bank import BankQuestion, NumericTemplate

# Each row holds a chapter, a question, the correct choice, three distractors and an explanation.
CHEMISTRY = (
    ("01", "Which technique separates sand from water?", "Filtration", "Crystallisation", "Fractional distillation", "Chromatography", "Sand stays in the filter and water passes through."),
    ("01", "Which instrument delivers a fixed 25.0 cm³ volume of solution accurately?", "Volumetric pipette", "Beaker", "Conical flask", "Spatula", "A volumetric pipette is calibrated to deliver one volume."),
    ("02", "Why do particles diffuse faster in a warmer liquid?", "Their average kinetic energy is greater.", "They become heavier.", "They stop colliding.", "They change into ions.", "Higher temperature means faster random motion."),
    ("02", "Which change is a physical process?", "Water freezing", "Iron rusting", "Methane burning", "Magnesium forming an oxide", "Freezing changes the state while leaving the chemical identity the same."),
    ("03", "Why does molten sodium chloride conduct electricity?", "Its ions can move.", "Its molecules carry electrons between electrodes.", "Its atoms become neutral.", "Its ions are fixed in a lattice.", "Mobile ions carry charge in the melt."),
    ("03", "What is shared in a covalent bond?", "A pair of electrons", "A pair of protons", "A pair of neutrons", "Two nuclei", "A covalent bond is a shared pair of electrons."),
    ("04", "What is the empirical formula of H₂O₂?", "HO", "H₂O₂", "H₂O", "O₂", "The simplest whole-number ratio of hydrogen to oxygen is 1:1."),
    ("04", "What does the coefficient 2 in 2H₂O indicate in a balanced equation?", "Two molecules or two moles of water", "Two oxygen atoms in each water molecule", "A charge of 2+", "A concentration of 2 mol/dm³", "A coefficient scales the whole chemical formula."),
    ("05", "What are the products of hydrochloric acid reacting with sodium hydroxide?", "Sodium chloride and water", "Sodium chloride and hydrogen", "Sodium hydroxide and water", "Sodium chloride and carbon dioxide", "Acid plus alkali gives a salt and water."),
    ("05", "Which gas is released when an acid reacts with a carbonate?", "Carbon dioxide", "Hydrogen", "Nitrogen", "Oxygen", "An acid-carbonate reaction produces a salt, water and carbon dioxide."),
    ("06", "Which result identifies carbon dioxide?", "Limewater turns milky.", "A glowing splint relights.", "A lighted splint gives a squeaky pop.", "Damp red litmus turns blue.", "Carbon dioxide forms a suspension of calcium carbonate in limewater."),
    ("06", "What happens when a lighted splint is used to test for hydrogen?", "A squeaky pop is heard.", "The glowing splint relights.", "Limewater turns milky.", "White fumes are always produced.", "Hydrogen ignites with a characteristic pop."),
    ("07", "How is oxidation defined in terms of electrons?", "Loss of electrons", "Gain of electrons", "Gain of neutrons", "Loss of protons", "Oxidation is electron loss."),
    ("07", "What happens to Cu²⁺ when it becomes Cu at a cathode?", "It gains two electrons.", "It loses two electrons.", "It gains two protons.", "It loses two neutrons.", "Reduction of Cu²⁺ to Cu is a gain of two electrons."),
    ("08", "What charge does an ion formed by a Group 1 metal normally have?", "+1", "+2", "−1", "0", "A Group 1 atom loses one outer electron."),
    ("08", "Which pair belongs to the same group of the periodic table?", "Chlorine and bromine", "Sodium and magnesium", "Oxygen and fluorine", "Carbon and neon", "Chlorine and bromine are halogens."),
    ("09", "Which observation is consistent with an exothermic reaction in an insulated cup?", "The mixture warms up.", "The mixture always freezes.", "The mixture cools down.", "The products have more chemical energy than the reactants.", "An exothermic reaction transfers energy to its surroundings."),
    ("09", "Which energy change occurs when a chemical bond is broken?", "Energy is absorbed.", "Energy is released.", "No energy is involved.", "Mass is converted into light.", "Breaking bonds requires energy."),
    ("10", "How does a catalyst increase the rate of a reaction?", "It provides a pathway with lower activation energy.", "It increases the activation energy.", "It adds energy to the products only.", "It raises the temperature of all reactants.", "A lower activation energy allows more collisions to be successful."),
    ("10", "Why does finely powdered calcium carbonate react faster with acid than large lumps of equal mass?", "A larger surface area is exposed.", "Each particle becomes hotter without heating.", "The acid changes into an alkali.", "The mass of calcium carbonate is greater.", "More exposed surface allows more collisions each second."),
    ("11", "Which test distinguishes ethene from ethane under ordinary test conditions?", "Ethene decolourises bromine water.", "Ethane decolourises bromine water.", "Ethene turns limewater milky.", "Ethane relights a glowing splint.", "Bromine adds across the double bond in ethene."),
    ("11", "Which homologous series contains compounds with a carbon-carbon double bond?", "Alkenes", "Alkanes", "Noble gases", "Alcohols as a defining feature", "A carbon-carbon double bond defines an alkene."),
    ("12", "Which pollutant forms when carbon-containing fuel burns incompletely?", "Carbon monoxide", "Helium", "Ozone as the only product", "Argon", "A restricted oxygen supply can lead to incomplete combustion and carbon monoxide."),
    ("12", "Which gas makes up the largest proportion of dry air?", "Nitrogen", "Oxygen", "Argon", "Carbon dioxide", "Nitrogen accounts for roughly 78% of dry air."),
)

BIOLOGY = (
    ("01", "Which cell structure controls exchange of substances between a cell and its surroundings?", "Cell surface membrane", "Nucleus", "Cell wall", "Chloroplast", "The cell surface membrane is selectively permeable."),
    ("01", "Which structure is the main site of aerobic respiration in a eukaryotic cell?", "Mitochondrion", "Vacuole", "Cell wall", "Nucleus", "Most aerobic respiration occurs in mitochondria."),
    ("02", "What is osmosis?", "Net movement of water through a partially permeable membrane from higher to lower water potential", "Movement of proteins through a cell wall", "Active movement of water using energy", "Movement of water from lower to higher water potential only", "Osmosis is passive water movement down its water potential gradient."),
    ("02", "Which process can move ions against their concentration gradient?", "Active transport", "Diffusion", "Osmosis", "Evaporation", "Active transport uses energy to move substances against a gradient."),
    ("03", "Which reagent tests for starch?", "Iodine solution", "Benedict's solution", "Biuret reagent", "Limewater", "Iodine turns blue-black in the presence of starch."),
    ("03", "Which change most directly explains enzyme activity falling sharply above its optimum temperature?", "The active site changes shape.", "All substrate molecules freeze.", "The enzyme becomes a lipid.", "The enzyme concentration must double.", "Heat can denature an enzyme and change its active site."),
    ("04", "Which structure most directly increases the surface area for absorption in the small intestine?", "Villi", "Alveoli", "Nephrons", "Bronchi", "Villi increase the intestinal surface area available for absorption."),
    ("04", "What does bile do to large fat droplets?", "Emulsifies them into smaller droplets", "Converts them directly into amino acids", "Hydrolyses all fat using lipase inside bile", "Makes them join into larger droplets", "Emulsification increases the area available for lipase."),
    ("05", "Which blood component carries most of the oxygen?", "Red blood cells", "Platelets", "Plasma proteins", "White blood cells", "Haemoglobin in red blood cells binds oxygen."),
    ("05", "Which blood vessel carries blood from the heart to the lungs?", "Pulmonary artery", "Pulmonary vein", "Aorta", "Vena cava", "The pulmonary artery carries blood from the right ventricle towards the lungs."),
    ("06", "Which feature of alveoli most directly shortens the diffusion path for gases?", "Walls that are one cell thick", "A dry surface", "A thick muscular covering", "A small total surface area", "Thin walls give a short diffusion distance."),
    ("06", "Which gas is used in aerobic respiration?", "Oxygen", "Nitrogen", "Carbon monoxide", "Hydrogen", "Aerobic respiration uses oxygen."),
    ("07", "Which waste product is formed in the liver from excess amino acids and removed by the kidneys?", "Urea", "Starch", "Oxygen", "Cellulose", "Urea formed in the liver is transported to the kidneys for excretion."),
    ("07", "At which structure does blood filtration begin in a nephron?", "Glomerulus", "Ureter", "Bladder", "Renal pelvis", "Small molecules pass from glomerular capillaries into the nephron."),
    ("08", "Which hormone lowers blood glucose after a meal?", "Insulin", "Glucagon", "Adrenaline", "Oestrogen", "Insulin promotes glucose uptake and storage as glycogen."),
    ("08", "Which response increases heat loss on a hot day?", "Sweating increases.", "Shivering increases.", "Sweating stops.", "Heat production from muscles rises through shivering.", "Evaporation of sweat transfers thermal energy away from the skin."),
    ("09", "Which preventive measure reduces the spread of a disease transmitted by mosquitoes?", "Remove standing water where mosquitoes breed.", "Keep windows open at all times.", "Use antibiotics on every healthy person.", "Avoid drinking cold water.", "Removing breeding sites lowers mosquito numbers."),
    ("09", "Why do antibiotics generally fail to cure viral infections?", "Viruses lack the bacterial structures and processes antibiotics target.", "Viruses are larger than all bacteria.", "Antibiotics are always needed to make antibodies.", "Viruses can only be killed by sugars.", "Antibiotics target bacterial processes or structures."),
    ("10", "Which plant tissue mainly transports water from roots to leaves?", "Xylem", "Phloem", "Epidermis", "Palisade mesophyll", "Xylem vessels conduct water and mineral ions."),
    ("10", "Which gas is released during photosynthesis?", "Oxygen", "Carbon dioxide as the photosynthetic product", "Nitrogen", "Hydrogen", "Oxygen is released in photosynthesis."),
    ("11", "Why is less energy available at higher trophic levels?", "Energy is transferred to the surroundings during respiration.", "Energy is created by consumers.", "Every organism at a trophic level is fully eaten.", "All ingested food is converted to new biomass.", "Respiration and unassimilated material reduce energy transferred to the next level."),
    ("11", "Which organism is a producer in a typical food chain?", "A green plant", "A grasshopper", "A frog", "A snake", "A green plant makes organic material using photosynthesis."),
    ("12", "Which molecule carries genetic information in a chromosome?", "DNA", "Starch", "Glycogen", "Water", "Chromosomes contain DNA carrying genes."),
    ("12", "Which base pairs with adenine in DNA?", "Thymine", "Cytosine", "Guanine", "Uracil", "Adenine pairs with thymine in DNA."),
    ("13", "What is fertilisation?", "Fusion of the nuclei of male and female gametes", "Release of an egg from the ovary", "Cell division of a zygote", "Transfer of pollen to a stigma", "Fertilisation restores the diploid chromosome number."),
    ("13", "What is pollination?", "Transfer of pollen from anther to stigma", "Fusion of gamete nuclei", "Growth of a seedling", "Release of seeds from a fruit", "Pollination brings pollen to the stigma."),
    ("14", "What genotype describes an individual with two different alleles for a gene?", "Heterozygous", "Homozygous dominant", "Homozygous recessive", "Hemizygous with two copies", "A heterozygote has two different alleles."),
    ("14", "If allele T is dominant to t, which genotype shows the recessive phenotype?", "tt", "TT", "Tt", "Both TT and Tt", "The recessive phenotype appears when both alleles are recessive."),
    ("01", "Which structure is found in a typical plant cell and is absent from a typical animal cell?", "Cellulose cell wall", "Cell surface membrane", "Cytoplasm", "Nucleus", "Plant cells have a cellulose wall outside the membrane."),
    ("10", "Which leaf structures allow carbon dioxide to enter from the surrounding air?", "Stomata", "Xylem vessels", "Root hairs", "Pollen tubes", "Carbon dioxide diffuses into the leaf through stomata."),
)

CHEMISTRY_TEMPLATES = (
    NumericTemplate("04", "{0} g of a compound has a molar mass of {1} g/mol. Find the amount of compound.", ((18,36,54),(18,36)), "mol", lambda m,r:(m/r,m*r,m/r+1,m/r/2), "Amount equals mass divided by molar mass."),
    NumericTemplate("04", "What is the mass of {0} mol of a substance with molar mass {1} g/mol?", ((2,3,4),(18,24,40)), "g", lambda n,m:(n*m,m/n,n+m,m-n), "Mass equals amount multiplied by molar mass."),
    NumericTemplate("04", "A solution contains {0} mol of solute in {1} dm³. What is its concentration?", ((2,3,4),(5,8,10)), "mol/dm³", lambda n,v:(n/v,n*v,v/n,n/v/2), "Concentration equals amount divided by volume in dm³."),
    NumericTemplate("04", "What amount of solute is in {0} dm³ at a concentration of {1} mol/dm³?", ((2,3,4),(5,7)), "mol", lambda v,c:(v*c,c/v,v+c,c-v), "Amount equals concentration multiplied by volume."),
    NumericTemplate("04", "At room conditions one mole of gas occupies 24 dm³. Find the volume of {0} mol of gas.", ((2,3,4,5),), "dm³", lambda n:(24*n,24/n,n+24,24*n/2), "Multiply the amount by the molar gas volume."),
    NumericTemplate("04", "At room conditions one mole of gas occupies 24 dm³. How many moles are in {0} dm³ of gas?", ((48,72,96,120),), "mol", lambda v:(v/24,24/v,v*24,v/12), "Divide the gas volume by 24 dm³/mol."),
    NumericTemplate("05", "HCl and NaOH react in a 1:1 mole ratio. How many moles of HCl neutralise {0} mol of NaOH?", ((2,3,4,5),), "mol", lambda n:(n,2*n,n/2,n+1), "A 1:1 ratio requires equal amounts."),
    NumericTemplate("05", "Mg + 2HCl → MgCl₂ + H₂. How many moles of HCl react with {0} mol of Mg?", ((2,3,4,5),), "mol", lambda n:(2*n,n,4*n,3*n), "Two moles of HCl react per mole of Mg."),
    NumericTemplate("09", "A reaction mixture warms from {0} °C to {1} °C. What is its temperature rise?", ((19,21,24),(37,42,46)), "°C", lambda a,b:(b-a,b+a,b,b-a+5), "Subtract the initial temperature from the final temperature."),
    NumericTemplate("10", "A reaction produces {0} cm³ of gas in {1} s. What is its average rate of gas production?", ((24,48,72),(4,6,8)), "cm³/s", lambda v,t:(v/t,v*t,t/v,v/t/2), "Divide the volume produced by the time taken."),
    NumericTemplate("10", "A reaction produces gas at an average {0} cm³/s for {1} s. What volume is produced?", ((2,3,4),(5,8,10)), "cm³", lambda r,t:(r*t,r+t,t/r,r*t/2), "Multiply average rate by time."),
    NumericTemplate("02", "An atom has atomic number {0} and mass number {1}. How many neutrons does it contain?", ((8,10),(22,24,26)), "", lambda z,a:(a-z,z,a,a+z), "Subtract atomic number from mass number."),
    NumericTemplate("02", "An atom has {0} protons and {1} neutrons. What is its mass number?", ((6,8),(10,12,14)), "", lambda p,n:(p+n,p,n,p+n+1), "Add protons and neutrons."),
    NumericTemplate("03", "A compound has {0} formula units. Each formula unit contains two chloride ions. How many chloride ions are present?", ((3,4,5,6),), "", lambda n:(2*n,n,3*n,4*n), "Multiply the number of formula units by two."),
    NumericTemplate("07", "Each Mg atom loses two electrons to form Mg²⁺. How many electrons do {0} Mg atoms lose?", ((3,4,6,8),), "", lambda n:(2*n,n,3*n,4*n), "Multiply the number of atoms by the two electrons each loses."),
    NumericTemplate("11", "Complete combustion of one mole of methane produces one mole of CO₂. Find the amount of CO₂ from {0} mol of methane.", ((2,3,4,5),), "mol", lambda n:(n,n/2,2*n,3*n), "The stoichiometric ratio is one mole of carbon dioxide per mole of methane."),
)

BIOLOGY_TEMPLATES = (
    NumericTemplate("01", "An image is {0} mm long and the actual object is {1} mm long. What is the magnification?", ((60,72,96),(2,3,4)), "×", lambda a,b:(a/b,a*b,b/a,a-b), "Magnification equals image length divided by actual length."),
    NumericTemplate("02", "A potato strip starts at {0} g and reaches {1} g after soaking. By how much does its mass increase?", ((2,3,4),(9,10,11)), "g", lambda a,b:(b-a,b,a,a+b), "Subtract the initial mass from the final mass."),
    NumericTemplate("05", "A heart pumps {0} cm³ of blood per beat and beats {1} times per minute. What is its cardiac output?", ((50,60,70),(72,80)), "cm³/min", lambda v,b:(v*b,v+b,b/v,v*b/2), "Multiply stroke volume by heart rate."),
    NumericTemplate("06", "A student takes {0} breaths in {1} minutes. What is the average breathing rate?", ((60,72,90),(4,5,6)), "breaths/min", lambda b,t:(b/t,b*t,t/b,b/t/2), "Divide the number of breaths by elapsed minutes."),
    NumericTemplate("10", "An oxygen sensor records an increase of {0} units over {1} minutes. What is the average rate of increase?", ((24,48,60),(4,6,8)), "units/min", lambda n,t:(n/t,n*t,t/n,n/t/2), "Divide the change by the elapsed time."),
    NumericTemplate("10", "A leafy shoot loses {0} g of water in {1} h. What is its average rate of water loss?", ((12,18,24),(3,4,6)), "g/h", lambda m,t:(m/t,m*t,t/m,m/t/2), "Divide water mass lost by the time taken."),
    NumericTemplate("11", "A population contains {0} individuals in a habitat of {1} m². What is its population density?", ((48,72,96),(4,6,8)), "individuals/m²", lambda n,a:(n/a,n*a,a/n,n/a/2), "Divide population size by habitat area."),
    NumericTemplate("11", "A food sample contains {0} kJ and {1} kJ is transferred to the next trophic level. How much was not transferred to that level?", ((120,150,180),(12,15,18)), "kJ", lambda a,b:(a-b,b,a,a+b), "Subtract the energy transferred from the starting amount."),
    NumericTemplate("12", "A DNA sample contains {0} adenine bases and {1} cytosine bases across both strands. How many thymine bases does it contain?", ((12,18,24),(31,37,41)), "", lambda a,c:(a,c,a+c,c-a), "Every adenine is paired with one thymine."),
    NumericTemplate("14", "What is 25% of {0} offspring, the expected number showing a recessive trait in a simplified heterozygote cross?", ((40,80,120),), "", lambda n:(n/4,n/2,n*3/4,n), "In a simple Tt × Tt cross, one of the four genotype combinations is recessive."),
)


def science_paper_questions(subject: str, rng: Random) -> list[BankQuestion]:
    concepts, templates = (CHEMISTRY, CHEMISTRY_TEMPLATES) if subject == "chemistry" else (BIOLOGY, BIOLOGY_TEMPLATES)
    questions = [
        BankQuestion(chapter, "foundation", prompt, correct, (one, two, three), explanation)
        for chapter, prompt, correct, one, two, three, explanation in concepts
    ]
    questions.extend(template.generate(rng) for template in templates)
    rng.shuffle(questions)
    return questions

