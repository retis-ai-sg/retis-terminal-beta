"""
Schema definitions for `prompits.core.schema`.

Prompits provides the core HTTP-native agent runtime, Plaza coordination layer, and
pool/practice infrastructure for FinMAS. Within Prompits, the core package defines the
shared abstractions that the rest of the runtime builds on.

Core types exposed here include `DataType`, `RowSchema`, `Schema`, and `TableSchema`, which carry the main behavior or state managed by this module.
"""

# Schema is the base of the classes that describe the data in a Pool

from enum import Enum
from typing import Dict, Any, List
import jsonschema
from prompits.core.pit import Pit, PitAddress

# an enum class for data types
class DataType(Enum):
    """
    Enumeration of supported data types in the system.

    This enum defines the possible data types that can be used in schemas
    and for storing data in pools, and reads one from its name.
    """
    STRING = "string"
    INTEGER = "integer"
    FLOAT = "float"
    REAL = "real"
    BOOLEAN = "boolean"
    DATETIME = "datetime"
    DATE = "date"
    TIME = "time"
    JSON = "json"
    OBJECT = "object"
    ARRAY = "array"
    GRAPH = "graph"
    VECTOR = "vector"
    UUID = "uuid"
    NULL = "null"

    @classmethod
    def from_string(cls, type_str: str):
        """
        Convert a string to a DataType enum value.

        Args:
            type_str: String representation of the data type

        Returns:
            DataType: The corresponding DataType enum value
        """
        type_map = {
            "string": cls.STRING,
            "integer": cls.INTEGER,
            "real": cls.FLOAT,
            "number": cls.FLOAT,  # For backward compatibility
            "boolean": cls.BOOLEAN,
            "datetime": cls.DATETIME,
            "json": cls.JSON,
            "object": cls.OBJECT,
            "array": cls.ARRAY,
            "null": cls.NULL,
            "graph": cls.GRAPH,
            "vector": cls.VECTOR
        }
        return type_map.get(type_str.lower(), cls.STRING)


class Schema(Pit):
    """
    Base class for data schemas.

    Schema is used to define the structure of data in the system. The types
    of schemas (TableSchema, RowSchema) inherit from this class.
    """

    def __init__(self, name: str, description: str, schema: Dict[str, Any]):
        """
        Initialize a Schema instance.

        Args:
            name: The name of the schema
            description: A description of what the schema represents
            schema: Dictionary containing the JSON schema definition

        Raises:
            ValueError: If the provided schema is not valid JSON schema
        """
        super().__init__(name=name, description=description, address=PitAddress(), meta={"schema_type": self.__class__.__name__})
        self.schema = schema
        # check schema is a valid json schema 
        try:
            jsonschema.validate(schema, {})
        except Exception as e:
            raise ValueError(f"Invalid schema: {e}")


# TableSchema is a json schema for a table
# contains name, description, primary key, and rowSchema
# rowSchema is a json schema for a row of the table
# Example:
# {
#     "name": "table_name",
#     "description": "description",
#     "primary_key": ["field_name1", "field_name2"],
#     "rowSchema": {
#         "description": "description",
#         "columns": [
#             {
#                 "name": "field1",
#                 "description": "description",
#                 "type": "STRING"
#             },
#             {
#                 "name": "field2",
#                 "description": "description",
#                 "type": "JSON"
#             }
#         ]
#     ]
# }


class TableSchema(Schema):
    """
    Schema for database tables.

    TableSchema defines the structure of a database table, including its
    name, description, primary key(s), and the schema for individual rows.
    It is used for table creation.
    """

    def __init__(self, schema: Dict[str, Any]):
        """
        Initialize a TableSchema instance.

        Args:
            schema: Dictionary containing the table schema definition,
                   including name, description, primary key, and row schema

        Raises:
            ValueError: If the schema is not valid for a table
        """
        super().__init__(schema["name"], schema["description"], schema)
        self.schema = schema
        self.rowSchema = RowSchema(schema.get("rowSchema", {}))
        self.primary_key = schema.get("primary_key", [])
        self.unique_constraints = self._normalize_unique_constraints(schema.get("unique_constraints", []))
        self.foreign_keys = self._normalize_foreign_keys(schema.get("foreign_keys", []))
        self.name = schema.get("name", "")
        self.description = schema.get("description", "")

    @staticmethod
    def _normalize_unique_constraints(value: Any) -> List[List[str]]:
        """Internal helper to normalize the unique constraints."""
        constraints: List[List[str]] = []
        raw_constraints = value if isinstance(value, list) else []
        for entry in raw_constraints:
            if isinstance(entry, str):
                columns = [entry.strip()]
            elif isinstance(entry, list):
                columns = [str(column).strip() for column in entry]
            else:
                continue
            normalized = [column for column in columns if column]
            if normalized:
                constraints.append(normalized)
        return constraints

    @staticmethod
    def _normalize_foreign_keys(value: Any) -> List[Dict[str, Any]]:
        """Internal helper to normalize the foreign keys."""
        normalized_foreign_keys: List[Dict[str, Any]] = []
        raw_foreign_keys = value if isinstance(value, list) else []
        for entry in raw_foreign_keys:
            if not isinstance(entry, dict):
                continue
            raw_columns = entry.get("columns")
            if isinstance(raw_columns, str):
                columns = [raw_columns.strip()]
            elif isinstance(raw_columns, list):
                columns = [str(column).strip() for column in raw_columns]
            else:
                columns = []
            columns = [column for column in columns if column]
            references = entry.get("references") if isinstance(entry.get("references"), dict) else {}
            reference_table = str(references.get("table") or "").strip()
            raw_reference_columns = references.get("columns")
            if isinstance(raw_reference_columns, str):
                reference_columns = [raw_reference_columns.strip()]
            elif isinstance(raw_reference_columns, list):
                reference_columns = [str(column).strip() for column in raw_reference_columns]
            else:
                reference_columns = []
            reference_columns = [column for column in reference_columns if column]
            if not columns or not reference_table or not reference_columns or len(columns) != len(reference_columns):
                continue
            foreign_key: Dict[str, Any] = {
                "columns": columns,
                "references": {
                    "table": reference_table,
                    "columns": reference_columns,
                },
            }
            on_delete = str(entry.get("on_delete") or "").strip().upper()
            if on_delete:
                foreign_key["on_delete"] = on_delete
            on_update = str(entry.get("on_update") or "").strip().upper()
            if on_update:
                foreign_key["on_update"] = on_update
            normalized_foreign_keys.append(foreign_key)
        return normalized_foreign_keys


class RowSchema(Schema):
    """
    Schema for database table rows.

    RowSchema defines the structure and validation rules for individual rows
    in a database table, including column names, types, and constraints.
    """

    def __init__(self, schema: Dict[str, Any]):
        """
        Initialize a RowSchema instance.

        Args:
            schema: Dictionary containing the row schema definition,
                   including column specifications
        """
        super().__init__("row", "datarow", schema)
        self.schema = schema
        self.columns = {key:schema[key] for key in schema.keys()}
