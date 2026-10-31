"""Check evidence in a proposed generation recipe, not semantic match quality."""
import hashlib
import math
from pathlib import Path

VISUAL = {'face','face_features','bone_structure','face_coloring','face_lighting','costume','palette','light','value','edge','contrast','proportion','pose','background','craft','identity','signature'}


def recipe_issues(lib, recipe):
    issues = []
    project=lib.projects().context()
    if project and recipe.get('project_id') not in (None,project['id']):
        issues.append('配方属于其他创作项目，请在当前项目重新匹配参考')
    if 'reference_plan' in recipe:
        from packs import Packs
        plan = recipe['reference_plan']
        if not isinstance(plan,dict) or plan.get('revision') != Packs(lib).reference_plan()['revision']:
            issues.append('UI基础库设置已改变，请读取reference-plan并重新核对配方')
        elif (plan.get('project') or {}).get('id') != (project or {}).get('id'):
            issues.append('UI创作项目已改变，请读取reference-plan并重新匹配参考')
    shared = recipe.get('shared_style', {})
    for dim in ('face','costume','palette','light','value','edge','contrast','texture'):
        if not shared.get(dim):
            issues.append('缺少全组画风重构规则: ' + dim)
    matching = recipe.get('matching', {})
    scope = matching.get('library_scope', [])
    corpus = matching.get('corpus_review', [])
    linked = {(v.get('ref_id'), v.get('version')) for v in recipe.get('references', [])}
    if not scope or not corpus:
        issues.append('缺少指定库范围与候选查阅记录')
    reviewed = {r.get('library_id') for r in corpus if r.get('candidate_ids') and r.get('scope_note')}
    for library in scope:
        if library not in reviewed:
            issues.append('缺少库的候选查阅范围: ' + str(library))
    for char in recipe.get('characters', []):
        name = char.get('id', '?')
        assessment = char.get('role_assessment', {})
        if not all(assessment.get(k) for k in ('narrative_role','moral_position','basis')):
            issues.append(name + ': 缺少叙事立场、正反派判断及依据（可明确未知）')
        uses = char.get('matches', [])
        search=char.get('search_record',{})
        if not search.get('criteria') or not search.get('candidate_ids'):
            issues.append(name + ': 缺少该角色独立检索的条件和候选记录')
        if search.get('required_gaps'):
            issues.append(name + ': 仍有未补齐的必要参考缺口')
        if not uses:
            issues.append(name + ': 未记录逐人匹配')
        totals = {}
        for use in uses:
            library = use.get('library_id')
            if library not in scope:
                issues.append(name + ': 引用了指定范围外的库')
            rid = use.get('ref_id')
            if rid not in search.get('candidate_ids',[]):
                issues.append(name + ': 入选参考不在该角色的独立候选记录中')
            if (rid,use.get('version')) not in linked:
                issues.append(name + ': 逐人参考未加入批次版本引用')
            candidates = {x for row in corpus if row.get('library_id') == library for x in row.get('candidate_ids', [])}
            if rid not in candidates:
                issues.append(name + ': 入选参考未出现在候选查阅记录中')
            if not use.get('profile_basis'):
                issues.append(name + ': 缺少人物资料引用依据')
            try:
                lib.check_ref(use)
                ref = lib.get('ref', rid, use['version'])
            except (ValueError, KeyError, TypeError) as e:
                issues.append(name + ': 无效参考 ' + str(e))
                continue
            dims = use.get('dimensions', {})
            if not dims:
                issues.append(name + ': 缺少逐维度影响权重')
            for dim, weight in dims.items():
                if dim not in VISUAL | {'personality'}:
                    issues.append(name + ': 未识别的影响维度 ' + str(dim))
                if type(weight) not in (int,float) or not math.isfinite(weight) or weight < 0:
                    issues.append(name + ': 权重需为有限非负数')
                else:
                    totals[dim] = totals.get(dim, 0) + weight
            if any(dim in VISUAL and type(w) in (int,float) and w > 0 for dim,w in dims.items()):
                image = use.get('image', {})
                try:
                    index=image['index']
                    if type(index) is not int or index < 0:
                        raise ValueError('图片序号需为非负整数')
                    im = ref['images'][index]
                    if im.get('reference_eligible') is False:
                        raise ValueError('该立绘阶段/变体已被当前参考策略排除')
                    if im.get('role')=='character-signature' and any(k in VISUAL-{'signature'} and type(w) in (int,float) and w>0 for k,w in dims.items()):
                        raise ValueError('签名图仅用于签名字形，不作为人体、衣装或主画风参考')
                    p = Path(image['path'])
                    if not p.is_absolute():
                        p = lib.path.parent / p
                    # Read-only: the host must supply the actual local input image.
                    if hashlib.sha256(p.read_bytes()).hexdigest() != image['sha256']:
                        raise ValueError('所选图片哈希不一致')
                    expected=im.get('sha256')
                    if not expected and im.get('url'):
                        row=lib.db.execute('SELECT hash FROM downloads WHERE ref_id=? AND version=? AND url=?',
                                           (rid,use['version'],im['url'])).fetchone()
                        expected=row[0] if row else None
                    if expected != image['sha256']:
                        raise ValueError('图片哈希不能对应到参考条目的图片记录')
                    if use.get('use') == 'style' and im.get('native_to_work') is not True:
                        raise ValueError('画风参考必须逐图标注为本作原生；客串/未知不能混入')
                    if use.get('use') not in ('style','design','identity','craft'):
                        raise ValueError('需标明style/design/identity/craft的引用用途')
                except (ValueError, KeyError, IndexError, TypeError, OSError) as e:
                    issues.append(name + ': 图片引用不完整 ' + str(e))
        if not totals.get('personality'):
            issues.append(name + ': 缺少性格到参考的匹配')
        if not any(totals.get(d,0) > 0 for d in VISUAL-{'signature'}):
            issues.append(name + ': 缺少实际图像参考')
        for dim, total in totals.items():
            if not math.isclose(total, 1, abs_tol=1e-6):
                issues.append(name + ': ' + dim + '维度权重之和需为1')
    if not recipe.get('characters'):
        issues.append('缺少目标角色')
    return issues
