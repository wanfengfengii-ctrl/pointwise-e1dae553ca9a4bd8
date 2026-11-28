from catalog.revisions import freeze_catalog
from museum_core import transaction


SAMPLE_CATALOG = {
    'area': {'area_id': 'hall', 'entrance_device': 'door', 'junction_device': 'fork'},
    'nodes': [
        {'node_id': 'E', 'title': '入口', 'text': ''},
        {'node_id': 'J', 'title': '岔口', 'text': ''},
        {'node_id': 'X', 'title': '陶器柜', 'text': '陶罐用于储水。'},
        {'node_id': 'Y', 'title': '织物柜', 'text': '织物采用平纹。'},
    ],
    'connections': [
        {'from_node': 'E', 'to_node': 'J', 'metres': 4},
        {'from_node': 'J', 'to_node': 'X', 'metres': 7},
        {'from_node': 'J', 'to_node': 'Y', 'metres': 9},
    ],
}


def initialize_sample_catalog(connection):
    with transaction(connection):
        marker = connection.execute(
            "SELECT value FROM settings WHERE key = 'sample_catalog_id'"
        ).fetchone()
        if marker is not None:
            return marker['value']
        # All catalog and operational records belong to a registered area.
        if connection.execute('SELECT 1 FROM areas LIMIT 1').fetchone() is not None:
            return None
        catalog = freeze_catalog(connection, SAMPLE_CATALOG)
        connection.execute(
            "INSERT INTO settings(key, value) VALUES ('sample_catalog_id', ?)",
            (catalog.catalog_id,),
        )
        return catalog.catalog_id
