from sqlalchemy import Table, Column, Integer, Numeric, String, Identity, DateTime, CLOB, ForeignKey, inspect
from sqlalchemy.orm import relationship, backref
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.sql import func

#constant declaration
TABLE_REG_TRANS_PTY_INFO = 'reg_trans_pty_info'

REC_STATUS_ACTIVE = 'A'
REC_STATUS_DELETED = 'D'

#create declarative_base instance
Base = declarative_base()

PTY_DEVELOPER_HENDERSON = 'HENDERSON'
PTY_DEVELOPER_SHKP = "SHKP"
PTY_DEVELOPER_WHEELOCK = "WHEELOCK"
PTY_DEVELOPER_SINO = "SINO"
PTY_DEVELOPER_CK = "CHEUNG KONG"
PTY_DEVELOPER_RK = "RK"  # ROAD KING
PTY_DEVELOPER_KWAH = "K WAH"
PTY_DEVELOPER_CHINACHEM = "CHINACHEM"
PTY_DEVELOPER_ASCEND = "ASCEND"
PTY_DEVELOPER_ASIA_STANDARD = "ASIA STANDARD"
PTY_DEVELOPER_BILLION = "BILLION"
PTY_DEVELOPER_CARRIANNA = "CARRIANNA"
PTY_DEVELOPER_CENTRALCON = "CENTRALCON"
PTY_DEVELOPER_CHEVALIER = "CHEVALIER"
PTY_DEVELOPER_CHINA_EVERGRANDE = "CHINA EVERGRANDE"
PTY_DEVELOPER_CHINA_MINMETALS = "CHINA MINMETALS"
PTY_DEVELOPER_CHINA_OVERSEAS = "CHINA OVERSEAS"
PTY_DEVELOPER_EASYKNIT = "EASYKNIT"
PTY_DEVELOPER_EMPEROR = "EMPEROR"
PTY_DEVELOPER_GOLDIN = "GOLDIN"
PTY_DEVELOPER_GRAND_MING = "GRAND MING"
PTY_DEVELOPER_GREAT_EAGLE = "GREAT EAGLE"
PTY_DEVELOPER_HYSAN = "HYSAN"
PTY_DEVELOPER_JESSVILLE_DEV = "JESSVILLE DEVELOPMENT"
PTY_DEVELOPER_KERRY = "KERRY"
PTY_DEVELOPER_KOWLOON_DEV = "KOWLOON DEVELOPMENT"
PTY_DEVELOPER_KWG = "KWG"
PTY_DEVELOPER_L_AVENUE = "L' AVENUE"
PTY_DEVELOPER_LAI_SUN = "LAI SUN"
PTY_DEVELOPER_MCC = "MCC"
PTY_DEVELOPER_NAN_FUNG = "NAN FUNG"
PTY_DEVELOPER_NEW_WORLD = "NEW WORLD"
PTY_DEVELOPER_STAR_PROPERTIES = "STAR PROPERTIES"
PTY_DEVELOPER_VANKE = "VANKE"
PTY_DEVELOPER_WINGTAI = "WINGTAI"
PTY_DEVELOPER_YU_TAI_HING = "YU TAI HING"


class RegTransPtyInfo(Base):
    __tablename__ = TABLE_REG_TRANS_PTY_INFO
    
    reg_trans_pty_info_id = Column(Integer, Identity(start=1), primary_key=True)
    pty_rt_name =  Column(String(255))
    pty_rt_address = Column(String(255))
    pty_rt_phase = Column(String(255))
    pid = Column(Integer)
    developer = Column(String(255))
    rec_status = Column(String(1), default=REC_STATUS_ACTIVE)
    update_at = Column(DateTime(timezone=False), default=func.now(), onupdate=func.now())
    create_at = Column(DateTime(timezone=False), default=func.now())
    update_by = Column(String(50))

