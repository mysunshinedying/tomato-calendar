"""프로그램 정보: 만든 사람, 버전, 버그 신고."""
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton

MAKER, MAIL = "@mysunshinedying", "bizecommission@gmail.com"
ICON = "Phosphor Icons (MIT)", "https://phosphoricons.com"
STORY = "개발은 Python으로 Claude를 통하여 바이브코딩으로 만들었습니다."
CARE = "유지보수는 정기적으로 이루어질 예정입니다."
BUGS = "버그를 발견하면 위 주소로 메일을 보내주세요. 쓰는 버전과 언제, 무엇을 하다가 생겼는지와 화면 캡처를 함께 보내주시면 큰 도움이 됩니다."


def fill(box, name, update, small):
    """box(세로 배치)에 정보를 채운다. small = 설명 글씨를 만드는 함수."""
    row = QHBoxLayout()
    row.addWidget(QLabel(f"{name} {update.version}"), 1)
    if update.on:
        row.addWidget(button("업데이트 확인", lambda _: update.check(True)))
    box.addLayout(row)
    row = QHBoxLayout()
    row.addWidget(QLabel("만든 사람"), 1)
    row.addWidget(QLabel(MAKER))
    box.addLayout(row)
    row = QHBoxLayout()
    row.addWidget(QLabel("아이콘"), 1)
    icon = QLabel(f'<a href="{ICON[1]}" style="color: palette(text)">{ICON[0]}</a>', openExternalLinks=True)
    icon.setToolTip(ICON[1])
    row.addWidget(icon)
    box.addLayout(row)
    box.addWidget(small(f"{STORY}\n{CARE}"))
    row = QHBoxLayout()
    row.addWidget(QLabel("버그 신고"))
    row.addWidget(QLabel(MAIL), 1)
    row.addWidget(button("주소 복사", copy))
    box.addSpacing(6)
    box.addLayout(row)
    box.addWidget(small(BUGS))


def copy(b):
    QGuiApplication.clipboard().setText(MAIL)
    b.setText("복사했습니다")


def button(text, act):
    b = QPushButton(text)
    b.setAutoDefault(False)
    b.clicked.connect(lambda: act(b))
    return b
