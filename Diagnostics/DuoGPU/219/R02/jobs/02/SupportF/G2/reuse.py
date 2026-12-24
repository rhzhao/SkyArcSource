"""In-memory, fail-closed probe API for a future author draft. No writes, no installation."""
from cases import cases
from oracle import check_structure, boundary_grid
from controls import ORDER, edit, trial, reachability, verify_winner
from patch import registry, digest, A1, require, source


def examine(lib,arm,parent_sha,candidate):
    """Only issue a CPU counterexample on a supported single edit or known guard.
    Unknown code must be reviewed separately, never accepted by matching samples.
    """
    require(lib in ORDER and arm in ('FS','F'),'unknown parent')
    row=registry()['libraries'][lib]
    require(row[arm]==parent_sha,'wrong 221 parent')
    a=(A1/(lib+'.metal')).read_bytes().decode()
    parent=source(a,arm)
    result=dict(parent=parent_sha,candidate=digest(candidate),hardware='UNVERIFIED',
                verdict='NO_COUNTEREXAMPLE_IN_SCOPE',mismatches=[],unsupported=[])
    for c in cases(arm,lib):
        if reachability(a,c).startswith('DEAD'):
            continue
        # Exact single-edit cases have a known operator-level interpretation.
        alt,_=edit(parent,c)
        if candidate!=alt:
            continue
        witness=trial(a,parent,lib,arm,c)
        result['mismatches'].append(witness)
        result['verdict']=witness['cpu_result']
        return result
    try:
        x,y=check_structure(a,candidate)
        verify_winner(candidate)
        for w,ny in boundary_grid():
            left,right=x(w,ny),y(w,ny)
            if left!=right:
                # The route extractor models daytime material logic only.
                result['mismatches'].append(dict(w=w,ny=ny,reference=left,draft=right))
                if lib in ('night','nocturnal'):
                    result['verdict']='DEAD_PATH_ONLY'
                else:
                    result['verdict']='CONDITIONAL_ROUTE_DIFFERENCE'
                break
    except (ValueError,KeyError,IndexError,SyntaxError) as ex:
        result['unsupported'].append(str(ex))
        result['verdict']='REVIEW_REQUIRED'
    if candidate!=parent and result['verdict']=='NO_COUNTEREXAMPLE_IN_SCOPE':
        result['verdict']='REVIEW_REQUIRED'
        result['unsupported'].append('novel source outside pinned parent, no hardware proof')
    return result
