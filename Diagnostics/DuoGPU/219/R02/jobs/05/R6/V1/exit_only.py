"""Optional offline two-line delta for the standalone V3 host from R6.

It changes neither registration nor collection. Only the final return code
of the already existing wait is bound to the existing terminal check.
"""
from collector import one


def strengthen(source):
    start='            console_status=proc.poll()\n            if console_status is None:\n'
    old='                proc.wait(timeout=15)\n    if ledger:\n'
    check='if (console_status not in (None,0) or not final.startswith(tail)'
    if source.count('def ledger_receipt(')!=1 or source.count(start)!=1 or source.count(old)!=1:
        raise ValueError('Not the expected V3 ledger host')
    if not source.index(start)<source.index(old)<source.index(check)<source.index('ledger_receipt(final,'):
        raise ValueError('Unexpected V3 post-copy order')
    result=one(source,old,old.replace('proc.wait','console_status=proc.wait'))
    result=one(result,check,'if (type(console_status) is not int or console_status!=0 or not final.startswith(tail)')
    compile(result,'offline-V3-exit-only','exec')
    return result
