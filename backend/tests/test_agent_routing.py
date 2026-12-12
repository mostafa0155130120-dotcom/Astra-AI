from app.agents.graph import route

def test_code_request_routes_to_coding():
    assert route({"message":"Help debug this Python error"}) == "coding"

def test_email_request_routes_to_email():
    assert route({"message":"Draft an email"}) == "email"

def test_arabic_task_request_routes_to_task():
    assert route({"message":"ضيف مهمة أراجع المحاضرة"}) == "task"

def test_arabic_memory_request_routes_to_memory():
    assert route({"message":"افتكر إن عندي مشروع اسمه أسترا"}) == "memory"

def test_arabic_data_request_routes_to_data_analyst():
    assert route({"message":"حلل البيانات الموجودة في الملف"}) == "data_analyst"
