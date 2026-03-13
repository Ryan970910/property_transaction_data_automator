from typing import Any, List
import logging

class PseudoListFormat:
    def __init__(self):
        self.logger = logging.getLogger(__name__)        
        self.ListString: str = ''
        
    
    def ApplyListTemplate(self, ListTemplate: int, ContinuePreviousList: bool=True, ApplyTo: Any=None, DefaultListBehavior: Any=None):
        self.logger.info('*** "ApplyListTemplate" is not supported in pseudo object ***')

class PseudoTables:
    def __init__(self):    
        self.Count : int = 0
    
class PseudoParagraphFormat:
    def __init__(self):    
        self.TabStops: List[int] = []

class PseudoRange:
    def __init__(self):
        self.Text: str = None
        self.ListFormat: PseudoListFormat = PseudoListFormat()
        self.Tables: PseudoTables = PseudoTables() 
        self.ParagraphFormat: PseudoParagraphFormat = PseudoParagraphFormat()

    def __del__(self):    
        self.ListFormat = None
        self.Tables = None
        self.ParagraphFormat = None
    
class PseudoParagraph:
    def __init__(self):    
        self.FirstLineIndent:int = 0
        self.LeftIndent: int = 0
        self.Range: PseudoRange = PseudoRange()            
        
    def __del__(self):    
        self.Range = None
        
    
class PseudoWordDoc:
    def __init__(self):        
        self.Paragraphs: List[PseudoParagraph] = []

    def __del__(self):    
        self.Paragraphs = None
        
    def Close(self, save:bool=False):
        # empty the data in Paragraph
        self.Paragraphs = []
    
    