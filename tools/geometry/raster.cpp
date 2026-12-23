// 공용 직교 투영. 호스트는 연속 좌표·삼각형 인덱스와 출력 버퍼 크기를 먼저 검사한다.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
#endif

// 픽셀 중심 (x+.5,y+.5)에서 관찰자에 가장 가까운 깊이와 보간 좌표를 얻는다.
// 잘못된 정점 인덱스나 좌표를 받으면 결과 사용을 거부한다.
extern "C" EXPORT int d3d_raster(int w, int h, const double *xyz, int points,
                                 const int32_t *triangles, int count, int cull,
                                 float *depth, int32_t *faces, float *uv) {
    if (w <= 0 || h <= 0 || points < 3 || count < 0 || !xyz || !triangles || !depth || !faces || !uv)
        return 1;
    for (int i = 0; i < count; ++i) {
        const int32_t *ids = triangles + 3LL*i;
        const double *vertices[3];
        for (int j = 0; j < 3; ++j) {
            if (ids[j] < 0 || ids[j] >= points) return 2;
            vertices[j] = xyz + 3LL*ids[j];
            for (int k = 0; k < 3; ++k)
                if (!std::isfinite(vertices[j][k]) || std::abs(vertices[j][k]) > 1.e30) return 3;
        }
        const auto a = vertices[0], b = vertices[1], c = vertices[2];
        const double bx=b[0]-a[0], by=b[1]-a[1], cx=c[0]-a[0], cy=c[1]-a[1];
        const double det=bx*cy-by*cx;
        if (std::abs(det) < 1.e-11 || det*cull > 0.) continue;
        auto first=[](double x, int n) {return int(std::clamp(std::ceil(x-.5), 0., double(n)));};
        auto last=[](double x, int n) {return int(std::clamp(std::floor(x-.5), -1., double(n-1)));};
        const int x0=first(std::min({a[0],b[0],c[0]}),w), x1=last(std::max({a[0],b[0],c[0]}),w);
        const int y0=first(std::min({a[1],b[1],c[1]}),h), y1=last(std::max({a[1],b[1],c[1]}),h);
        for (int y=y0; y<=y1; ++y) for (int x=x0; x<=x1; ++x) {
            const double X=x+.5-a[0], Y=y+.5-a[1];
            const double u=(X*cy-Y*cx)/det, v=(Y*bx-X*by)/det;
            if (u < -1.e-8 || v < -1.e-8 || u+v > 1.+1.e-8) continue;
            const float z=float(a[2]+u*(b[2]-a[2])+v*(c[2]-a[2]));
            const int64_t pixel=int64_t(y)*w+x;
            if (z < depth[pixel]) {
                depth[pixel]=z;
                faces[pixel]=i;
                uv[2*pixel]=float(u);
                uv[2*pixel+1]=float(v);
            }
        }
    }
    return 0;
}
