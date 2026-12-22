# -*- coding: utf-8 -*-
from server.config import norm_dept


def test_it_and_jit_departments_do_not_collide():
    assert norm_dept("IT部") == "IT信息技术部门"
    assert norm_dept("IT") == "IT信息技术部门"
    assert norm_dept("IT信息技术部门") == "IT信息技术部门"
    assert norm_dept("JIT部") == "JIT运营部"
    assert norm_dept("JIT部门") == "JIT运营部"
    assert norm_dept("JIT运营部") == "JIT运营部"


def test_prefixed_latin_department_text_keeps_longest_meaning():
    assert norm_dept("A-JIT部") == "JIT运营部"
    assert norm_dept("运营部-美工组") == "运营部"
