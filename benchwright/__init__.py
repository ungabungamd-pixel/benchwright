"""Benchwright: a local engineering agent on AMD Lemonade.

Every model runs through one Lemonade server. A Lemonade Router policy picks the model for each step
(coding, mechanical/CAD, PCB, or a vision model when the input carries an image), and every number in an
answer comes from engcalc, a library of cited engineering calculators, through standard tool calling.
"""

__version__ = "0.1.0"
