# SEC G3 2027 study corpus

SEAB's [2027 G3 syllabus list](https://www.seab.gov.sg/secondary-education-certificate-sec/g3-syllabuses-for-school-candidates-2027/) maps the previous O-Level subjects to their SEC G3 successors. The chapter list follows SEAB's subject-content sections.

## Build a demo corpus

Set up a fresh PostgreSQL database using the [project README](../../README.md). Run this from the repository root to index the bundled TeachMe notes.

```powershell
.\.venv\Scripts\python.exe -m teachme.sec_corpus .\data\sec-g3-2027
```

The bundled starter notes contain reference material for all 74 syllabus chapters across the five subjects. The build reads `curriculum.json` and `starter-notes.json`. The first run may fetch the embedding model. `--inspect` shows the chapter map and bundled coverage without connecting to PostgreSQL. For a public demo, use a separate database and add only materials you have permission to use. [Evaluation questions and source references](../../evals/README.md)

## Extended local corpus

| Subject | O-Level → SEC G3 | PostgreSQL collection | Previously mapped external sources |
| --- | --- | --- | --- |
| Additional Mathematics | 4049 → K341 | `sec-2027-a-math` | [SEAB PDF](https://isomer-user-content.by.gov.sg/334/7609d80d-5786-44e8-b79f-f70e29925cd5/K341_y27_sy.pdf) · [Revision notes](https://thesingaporesyllabus.com/resources/notes/o-level-a-math) |
| Mathematics | 4052 → K310 | `sec-2027-e-math` | [SEAB PDF](https://isomer-user-content.by.gov.sg/334/332ca9aa-990e-49a7-9394-23e6db5544d4/K310_y27_sy.pdf) · [Revision notes](https://thesingaporesyllabus.com/resources/notes/o-level-e-math) |
| Physics | 6091 → K323 | `sec-2027-physics` | [SEAB PDF](https://isomer-user-content.by.gov.sg/334/93155982-3ccb-48e8-9b2b-c058aa5e291b/K323_y27_sy.pdf) · [Revision notes](https://thesingaporesyllabus.com/resources/notes/o-level-physics) |
| Chemistry | 6092 → K324 | `sec-2027-chemistry` | [SEAB PDF](https://isomer-user-content.by.gov.sg/334/db643e6e-c6a2-4da8-9a29-f12b8cbadcc9/K324_y27_sy.pdf) · [Revision notes](https://thesingaporesyllabus.com/resources/notes/o-level-chemistry) |
| Biology | 6093 → K325 | `sec-2027-biology` | [SEAB PDF](https://isomer-user-content.by.gov.sg/334/826da7d3-a4c3-4c1b-9f3d-a36007b7a8f6/K325_y27_sy.pdf) · [Revision notes](https://thesingaporesyllabus.com/resources/notes/o-level-biology) |

Use `--include-local-sources` to add the mapped syllabus PDFs and revision HTML files already in this folder when you have permission to use them. You must supply the files yourself. The build has no automatic source-document downloader. `--refresh-starter-notes` updates managed starter material in an existing database and preserves the other indexed sources.

```powershell
.\.venv\Scripts\python.exe -m teachme.postgres_store chapters sec-2027-physics
.\.venv\Scripts\python.exe -m teachme.chat --collection sec-2027-physics --chapter 02
```

Omit `--chapter` to search a whole subject. Syllabus hits cite the PDF filename and page. Revision website hits cite a chapter URL. TeachMe starter notes cite the syllabus and chapter code.

## Local Physics PDF references

The local G3 Physics collection also includes the PhysicsLens Graphs of Motion PDF under chapter `02` (Kinematics). The other PDFs below are reference copies for the earlier O-Level Physics example.

| Local PDF | Original source |
| --- | --- |
| `seab-2026-syllabus.pdf` | [SEAB 2026 Physics syllabus](https://isomer-user-content.by.gov.sg/334/42ee79d0-bb13-43f5-94ab-629729f88aa0/6091_y26_sy.pdf) |
| `the-singapore-syllabus-revision-notes.pdf` | [The Singapore Syllabus O-Level Physics revision notes](https://thesingaporesyllabus.com/resources/notes/o-level-physics) |
| `physicslens-kinematics.pdf` | [PhysicsLens Kinematics overview](https://learn.physicslens.com/kinematics/) |
| `physicslens-speed-velocity-and-acceleration.pdf` | [PhysicsLens Speed, Velocity and Acceleration](https://learn.physicslens.com/kinematics/speed-velocity-and-acceleration.html) |
| `physicslens-graphs-of-motion.pdf` | [PhysicsLens Graphs of Motion](https://learn.physicslens.com/kinematics/graphs-of-motion.html) |
| `physicslens-equations-of-motion.pdf` | [PhysicsLens Equations of Motion](https://learn.physicslens.com/kinematics/equations-of-motion.html) |

The revision notes and PhysicsLens PDFs are browser printouts. PhysicsLens simulations and quizzes are interactive on the original site.

## Further reading

- A-Math and E-Math have additional notes and formula sheets. [Maths Vault](https://mathvault.sg/study-notes)
- Physics has interactive topic explanations. [PhysicsLens Learn Physics](https://learn.physicslens.com/)
- Chemistry and Biology have additional O-Level explanations and practice. [Reviewston Study Notes](https://reviewston.com/study-notes/)

## Chapter codes

## K341 Additional Mathematics (10 chapters)

- `A1` Quadratic functions
- `A2` Equations and inequalities
- `A3` Surds
- `A4` Polynomials and partial fractions
- `A5` Binomial expansions
- `A6` Exponential and logarithmic functions
- `G1` Trigonometric functions, identities and equations
- `G2` Coordinate geometry in two dimensions
- `G3` Proofs in plane geometry
- `C1` Differentiation and integration

## K310 Mathematics (18 chapters)

- `N1` Numbers and their operations
- `N2` Ratio and proportion
- `N3` Percentage
- `N4` Rate and speed
- `N5` Algebraic expressions and formulae
- `N6` Functions and graphs
- `N7` Equations and inequalities
- `N8` Set language and notation
- `N9` Matrices
- `G1` Angles, triangles and polygons
- `G2` Congruence and similarity
- `G3` Properties of circles
- `G4` Pythagoras’ theorem and trigonometry
- `G5` Mensuration
- `G6` Coordinate geometry
- `G7` Vectors in two dimensions
- `S1` Data handling and analysis
- `S2` Probability

## K323 Physics (20 chapters)

- `01` Physical Quantities, Units and Measurement
- `02` Kinematics
- `03` Dynamics
- `04` Turning Effects of Forces
- `05` Pressure
- `06` Energy
- `07` Kinetic Particle Model of Matter
- `08` Thermal Processes
- `09` Thermal Properties of Matter
- `10` General Properties of Waves
- `11` Electromagnetic Spectrum
- `12` Light
- `13` Static Electricity
- `14` Current of Electricity
- `15` D.C. Circuits
- `16` Practical Electricity
- `17` Magnetism
- `18` Electromagnetism
- `19` Electromagnetic Induction
- `20` Radioactivity

## K324 Chemistry (12 chapters)

- `01` Experimental Chemistry
- `02` The Particulate Nature of Matter
- `03` Chemical Bonding and Structure
- `04` Chemical Calculations
- `05` Acid-Base Chemistry
- `06` Qualitative Analysis
- `07` Redox Chemistry
- `08` Patterns in the Periodic Table
- `09` Chemical Energetics
- `10` Rate of Reactions
- `11` Organic Chemistry
- `12` Maintaining Air Quality

## K325 Biology (14 chapters)

- `01` Cell Structure and Organisation
- `02` Movement of Substances
- `03` Biological Molecules
- `04` Nutrition in Humans
- `05` Transport in Humans
- `06` Respiration in Humans
- `07` Excretion in Humans
- `08` Homeostasis, Co-ordination and Response in Humans
- `09` Infectious Diseases in Humans
- `10` Nutrition and Transport in Flowering Plants
- `11` Organisms and their Environment
- `12` Molecular Genetics
- `13` Reproduction
- `14` Inheritance
