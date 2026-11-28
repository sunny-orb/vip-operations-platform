from app.operations_source import OperationsSource


def test_feishu_dimensions_project_only_authoritative_columns(monkeypatch):
    def read_rows(base, table, identity, columns):
        assert (base, identity) == ("example", "user")
        if table == "categories":
            assert set(columns) == {"款号", "名称", "类目", "分类"}
            return [{"款号": " k63066 ", "名称": "手套", "类目": "配饰", "分类": "保暖"}]
        assert table == "owners"
        assert set(columns) == {"款号", "名称", "负责人"}
        return [{"款号": "K63066", "名称": "手套", "负责人": "负责人 A"}]

    monkeypatch.setattr("app.operations_source.read_feishu_rows", read_rows)
    read = OperationsSource(base_token="example", identity="user", category_table="categories", owner_table="owners")
    assert read("categories").rows == ({
        "style_no": "K63066", "product_name": "手套", "category_l1": "配饰", "category_l2": "保暖",
    },)
    assert read("owners").rows == ({"style_no": "K63066", "product_name": "手套", "owner": "负责人 A"},)
    assert read("products").status == "awaiting_source"
