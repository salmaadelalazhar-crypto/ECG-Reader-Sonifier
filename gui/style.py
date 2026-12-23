"""High-contrast accessible stylesheet for ECG Reader & Sonifier."""


def stylesheet(rtl: bool = True) -> str:
    align = "right" if rtl else "left"
    return f"""
    QWidget {{
        background-color: #0E171D;
        color: #F2F7FA;
        font-family: "Segoe UI", Arial, sans-serif;
        font-size: 15px;
    }}
    QLabel#title {{
        font-size: 24px;
        font-weight: 700;
        color: #FFFFFF;
        text-align: {align};
    }}
    QLabel#h2 {{
        font-size: 19px;
        font-weight: 600;
        color: #9EE2F5;
    }}
    QLabel#report {{
        background-color: #16232C;
        border: 1px solid #2A4352;
        border-radius: 10px;
        padding: 14px;
        line-height: 1.5;
    }}
    QLabel[tone="info"] {{
        background-color: #173042;
        border: 1px solid #2E6488;
        border-radius: 8px;
        padding: 10px 14px;
    }}
    QLabel[tone="error"] {{
        background-color: #421C1C;
        border: 1px solid #A83E3E;
        border-radius: 8px;
        padding: 10px 14px;
    }}
    QPushButton {{
        background-color: #1E3A4C;
        color: #FFFFFF;
        border: 2px solid #3C6E8C;
        border-radius: 8px;
        padding: 10px 16px;
        font-weight: 600;
    }}
    QPushButton:hover, QPushButton:focus {{
        border-color: #7AD7F0;
        background-color: #274C63;
    }}
    QPushButton[kind="primary"] {{
        background-color: #136F85;
        border-color: #59C2DA;
    }}
    QPushButton[kind="download"] {{
        background-color: #1E5641;
        border-color: #45B084;
    }}
    QPushButton:disabled {{
        opacity: 0.55;
        color: #9FB1BD;
    }}
    QTableWidget {{
        background-color: #16232C;
        gridline-color: #2A4352;
        border: 1px solid #2A4352;
        border-radius: 8px;
    }}
    QHeaderView::section {{
        background-color: #1C3544;
        color: #FFFFFF;
        padding: 8px;
        border: none;
        font-weight: 600;
    }}
    QProgressBar {{
        background-color: #16232C;
        border: 1px solid #2A4352;
        border-radius: 6px;
        height: 16px;
        text-align: center;
    }}
    QProgressBar::chunk {{
        background-color: #36A5C2;
        border-radius: 5px;
    }}
    """
