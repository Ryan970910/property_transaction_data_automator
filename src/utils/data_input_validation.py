from pydantic import BaseModel
from typing import Union

class PL_Remark_Model(BaseModel):
    info_id: str = None
    info_text: str = None
    info_value: Union[float, None] = None
    info_value_text: Union[list,str, None] = None
    info_sup_text: Union[str, None] = None
    value_based: Union[str, None] = None
    price_based: Union[str, None] = None
    price_deduct_factor: Union[str, None] = None
    regex_code: Union[str, None] = None
    srpe_dev_doc_remark_id: int = None
    cond_id: Union[int, None] = None
    srpe_dev_doc_remark_info_ops_id: Union[int, None] = None
            
class Con_Field_Model(BaseModel):
    payment_plan: Union[list, None] = None
    symbol: Union[list,str, None] = None
    unit: Union[list, None] = None
    floor: Union[list, None] = None
    tower: Union[list, None] = None
    unit_type: Union[list, str, None] = None
    area: Union[str, None] = None