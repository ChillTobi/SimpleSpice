Version 4
SymbolType CELL
RECTANGLE Normal -64 -80 64 80
LINE Normal -64 -64 -80 -64
LINE Normal -64 0 -80 0
LINE Normal -64 32 -80 32
LINE Normal -64 64 -80 64
LINE Normal 64 -64 80 -64
LINE Normal 64 -32 80 -32
WINDOW 0 -64 -96 Left 2
WINDOW 3 -64 96 Left 2
SYMATTR Value CD4053
SYMATTR Prefix X
SYMATTR Description Analog changeover switch, connects X with X0 while A is low, else with X1
PIN -80 -64 LEFT 22
PINATTR PinName X
PINATTR SpiceOrder 1
PIN 80 -64 RIGHT 22
PINATTR PinName X0
PINATTR SpiceOrder 2
PIN 80 -32 RIGHT 22
PINATTR PinName X1
PINATTR SpiceOrder 3
PIN -80 0 LEFT 22
PINATTR PinName A
PINATTR SpiceOrder 4
PIN -80 32 LEFT 22
PINATTR PinName INH
PINATTR SpiceOrder 5
PIN -80 64 LEFT 22
PINATTR PinName VEE
PINATTR SpiceOrder 6
