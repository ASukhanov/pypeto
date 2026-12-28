"""Pypet for liteServer peak simulator with embedded plot
"""
# pylint: disable=invalid-name
__version__='v0.0.3 2026-10-17'#

#``````````````````Definitions````````````````````````````````````````````````
# Python expressions and functions, used in the spreadsheet.
_=' '
def span(x,y=1): return {'span':[x,y]}
def color(*v): return {'color':v[0]} if len(v)==1 else {'color':list(v)}
PyPath = 'python3 -m'
ButtonFont = {'font': ['Open Sans Extrabold', 14]}
#HeaderColor = {**color('lightCyan'), **just(1)}
lColor = color('lightGreen')
LEDButton = {'widget':'ledButton'}
LEDButton8 = {'widget':'ledButton8'}

#``````````````````PyPage Object``````````````````````````````````````````````
class PyPage():
    def __init__(self, instance=None,
            title="peakSimPlot"):
        """instance: supplied from command line option of main program"""
        if instance is None:
            instance = "localhost;9701"
        print(f'Instantiating Page {instance,title}')

        #``````````Mandatory class members starts here````````````````````````
        self.namespace = 'LITE'
        self.title = title

        #``````````Page attributes, optional`````````````````````````
        self.page = {**color(240,240,240)}

        #``````````Definition of columns`````````````````````````````
        self.columns = {
			1: {"justify": "center"},
			2: {"width": 50},
			3: {"width": 80},
			4: {"width": 60,"justify": "right"},
			5: {"width": 20},
			6: {"width": 40},
		}
        """`````````````````Configuration of rows`````````````````````````````
A row is a list of comma-separated cell definitions.
The cell definition is one of the following: 
  1)string, 2)device:parameters, 3)dictionary.
The dictionary is used when the cell requires extra features like color, width,
description etc. The dictionary is single-entry {key:value}, where the key is a 
string or device:parameter and the value is dictionary of the features.
        """
        D = instance+':dev1:'
        print(f'peakSimPlot_pp.py: D={D}')
        server = instance+':server:'
        pvplot = f"{PyPath} pvplot -a L:{D} x,y"
        plotButton = {'Plot': {'launch': f'{pvplot}', **lColor, **ButtonFont,
                               **span(2)}}

        self.rows = [
        ['Performance:', {server+'perf':span(3,1)},_,_,plotButton],#_,_,{_:{'embed':pvplot,**span(1,10)}}],
        ["run", {D+"run":span(2)},_,'debug:', server+'debug'],
        ["status", {D+"status":span(5)},_,_,_,_,{D+'clear':{'widget':'button'}}],
        ["frequency", D+"frequency",_,"nPoints:", D+"nPoints"],
        ["background", {D+"background":span(3,1)}],
        ["noise", D+"noise",{D+"noise":{"widget":"hslider"}}],
        ["swing:", D+"swing",{D+"swing":{"widget":"hslider"}}],
        ["peakPars", {D+"peakPars":span(5,1)}],
        ['yMin:', {D+'yMin':span(2)},_,'yMax:', {D+'yMax':span(2)}],
        ["rps", {D+"rps":span(2)},_,"cycle:", {D+"cycle":span(2)}],
        ["counter", D+"counter",_,"count up:", {D+"countUp":LEDButton},D+"countUp"],
        ["counterBits", {D+"counter":{**LEDButton8,**span(2)}}],
        ]
