"""FE-Rechnungen mit CalculiX, und ihr Fortschritt, solange sie laufen.

modell     der Prüfkörper als Eingabe für den Solver
mitlesen   was der Solver während der Rechnung schreibt, als Iterationen und Inkremente
ergebnis   Kraft, Weg und Spannungen je Inkrement
solver     wo er rechnet: auf diesem Rechner oder auf einem Cluster mit Slurm
auftrag    anlegen, abbrechen, was wartet und was sich nicht mehr meldet
rechnen    begleitet den Solver, verbucht den Fortschritt und das Ende
"""
