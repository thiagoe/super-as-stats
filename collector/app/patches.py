"""
Monkey-patches for bugs in the netflow library (v0.12.2).

Bug 1 — V9DataFlowSet padding loop (struct.error):
  padding_size = 4 - (length % 4) equals 4 when length is 4-byte aligned (should be 0).
  This lets the loop run one extra iteration into trailing padding bytes → struct.error.
  Fix: condition `offset + struct_len <= self.length` stops when there isn't room for
  another full record, regardless of padding size.

Bug 2 — V9OptionsDataFlowset unknown field types (ValueError):
  Options flowsets from Cisco/vendor exporters include field types not in V9_FIELD_TYPES
  (e.g., private IPFIX IEs). The library raises ValueError on the first unknown type,
  killing the entire packet parse — including already-parsed data flowsets in the same
  export packet. Fix: skip unknown option fields instead of raising.
"""

import ipaddress
import struct
import sys

import netflow.v9 as _v9


def _patched_v9_data_flowset_init(self, data: bytes, template) -> None:
    pack = struct.unpack('!HH', data[:4])
    self.template_id = pack[0]
    self.length = pack[1]
    self.flows = []

    offset = 4

    struct_format = '!'
    struct_len = 0
    for field in template.fields:
        flen = field.field_length
        if flen == 4:
            struct_format += 'L'
        elif flen == 2:
            struct_format += 'H'
        elif flen == 1:
            struct_format += 'B'
        else:
            struct_format += '%ds' % flen
        struct_len += flen

    # Original bug: `while offset <= (self.length - padding_size)` where
    # padding_size = 4 - (length % 4) equals 4 when length % 4 == 0 (aligned),
    # so the loop runs one extra iteration into trailing padding bytes.
    # Fix: stop when there isn't room for another complete record.
    while offset + struct_len <= self.length and offset + struct_len <= len(data):
        unpacked_values = struct.unpack(struct_format, data[offset:offset + struct_len])

        new_record = _v9.V9DataRecord()
        for field, value in zip(template.fields, unpacked_values):
            flen = field.field_length
            fkey = _v9.V9_FIELD_TYPES[field.field_type]

            if field.field_type in _v9.V9_FIELD_TYPES_CONTAINING_IP:
                try:
                    ip = ipaddress.ip_address(value)
                    new_record.data[fkey] = ip.compressed
                except ValueError:
                    pass
            elif flen in (1, 2, 4):
                new_record.data[fkey] = value
            else:
                if sys.byteorder != "little":
                    pass
                fdata = 0
                for idx, byte in enumerate(reversed(bytearray(value))):
                    fdata += byte << (idx * 8)
                new_record.data[fkey] = fdata

            offset += flen

        new_record.__dict__.update(new_record.data)
        self.flows.append(new_record)


def _patched_v9_options_data_flowset_init(self, data: bytes, template) -> None:
    pack = struct.unpack('!HH', data[:4])
    self.template_id = pack[0]
    self.length = pack[1]
    self.option_data_records = []

    offset = 4

    while offset < self.length:
        new_record = _v9.V9OptionsDataRecord()

        for scope_type, length in template.scope_fields.items():
            type_name = _v9.V9_SCOPE_TYPES.get(scope_type, scope_type)
            value = int.from_bytes(data[offset:offset + length], 'big')
            new_record.scopes[type_name] = value
            offset += length

        for field_type, length in template.option_fields.items():
            type_name = _v9.V9_FIELD_TYPES.get(field_type, None)
            is_bytes = False

            if not type_name:
                try:
                    from netflow.ipfix import IPFIXFieldTypes, IPFIXDataTypes
                    iana_type = IPFIXFieldTypes.by_id(field_type)
                    if iana_type:
                        type_name = iana_type.name
                        is_bytes = IPFIXDataTypes.is_bytes(iana_type)
                except Exception:
                    pass

            if not type_name:
                # Unknown field type — skip bytes and continue instead of raising ValueError.
                offset += length
                continue

            if is_bytes:
                value = data[offset:offset + length]
            else:
                value = int.from_bytes(data[offset:offset + length], 'big')

            new_record.data[type_name] = value
            offset += length

        self.option_data_records.append(new_record)

        if offset % 4 == 2:
            offset += 2


def apply() -> None:
    _v9.V9_FIELD_TYPES.setdefault(128, "BGP_ADJ_NEXT_AS")
    _v9.V9_FIELD_TYPES.setdefault(129, "BGP_ADJ_PREV_AS")
    _v9.V9DataFlowSet.__init__ = _patched_v9_data_flowset_init
    _v9.V9OptionsDataFlowset.__init__ = _patched_v9_options_data_flowset_init


def _patch_aggregate_flow_for_debug(runtime_class) -> None:
    """Log when link 7 (ALGAR xxxxxxxx) receives ip_version=6 bytes to diagnose template conflict."""
    import logging
    _orig = runtime_class.aggregate_flow

    def _patched(self, router_ip, ifindex, vlan, protocol, asn, direction, ip_version, bytes_count, packets_count, asn_origin):
        link_id = self.link_index.get((router_ip, ifindex, vlan))
        if link_id is None and vlan is not None:
            link_id = self.link_index.get((router_ip, ifindex, None))
        if link_id == 7 and ip_version == 6 and not hasattr(self, '_link7_v6_logged'):
            self._link7_v6_logged = True
            logging.getLogger("as_stats.collector").warning(
                "LINK7_V6: router=%s ifindex=%s asn=%s dir=%s bytes=%s",
                router_ip, ifindex, asn, direction, bytes_count
            )
        return _orig(self, router_ip, ifindex, vlan, protocol, asn, direction, ip_version, bytes_count, packets_count, asn_origin)

    runtime_class.aggregate_flow = _patched


def _patch_normalize_record_debug(runtime_class) -> None:
    """Log record fields when bytes_count seems abnormally large (> 10 GB raw)."""
    import logging
    _orig = runtime_class.normalize_record

    def _patched(self, record, protocol):
        result = _orig(self, record, protocol)
        if result and result.get("ip_version") == 6 and result.get("bytes", 0) > 10_000_000:
            if not hasattr(self, '_v6_large_logged'):
                self._v6_large_logged = set()
            src_as = result.get("src_as")
            if src_as not in self._v6_large_logged:
                self._v6_large_logged.add(src_as)
                logging.getLogger("as_stats.collector").warning(
                    "V6_LARGE bytes=%s src_as=%s dst_as=%s in_bytes=%s ipv6_src=%s all_keys=%s",
                    result.get("bytes"), src_as, result.get("dst_as"),
                    record.get("IN_BYTES"), record.get("IPV6_SRC_ADDR"),
                    list(record.keys()),
                )
        return result

    runtime_class.normalize_record = _patched
