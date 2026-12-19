"""{{title}}. 작업지와 원본에서 이 단계의 구조를 직접 설계한다."""
import bpy


def build(ctx):
    # docs/BLENDER.md의 ctx 함수와 bpy를 이용한다.
    # 부품이 없는 최종 조립 단계는 배치, 리그, 검사 기준점을 설정해도 된다.
    if ctx.stage["parts"]:
        raise NotImplementedError("부품표에 따라 이 단계의 메시를 먼저 만드세요.")


def pose(ctx, key):
    # key가 rest일 때 등록한 기본 자세가 유지된다.
    pass
