#include <libobsensor/ObSensor.hpp>
#include <chrono>
#include <cmath>
#include <iostream>
#include <cstdio>
#include <stdexcept>
#include <unistd.h>

int main() try {
    FILE *out = fdopen(dup(1), "wb");
    dup2(2, 1);
    ob::Context::setLoggerSeverity(OB_LOG_SEVERITY_WARN);
    ob::Pipeline pipe;
    auto color = pipe.getStreamProfileList(OB_SENSOR_COLOR)->getVideoStreamProfile(640, 480, OB_FORMAT_MJPG, 30);
    auto cfg = std::make_shared<ob::Config>();
    cfg->enableStream(color);
    auto profiles = pipe.getD2CDepthProfileList(color, ALIGN_D2C_SW_MODE);
    if (!profiles || !profiles->count()) throw std::runtime_error("No calibrated SW depth-to-color profile for this RGB mode");
    auto depth = profiles->getProfile(0)->as<ob::VideoStreamProfile>();
    std::cerr << "D2C input " << depth->width() << "x" << depth->height() << " @ " << depth->fps() << std::endl;
    cfg->enableStream(depth);
    cfg->setAlignMode(ALIGN_D2C_SW_MODE);
    cfg->setDepthScaleRequire(true);
    pipe.start(cfg);
    auto until = std::chrono::steady_clock::now() + std::chrono::seconds(6);
    while (std::chrono::steady_clock::now() < until) {
        auto frames = pipe.waitForFrames(500);
        if (!frames) continue;
        auto rgb = frames->colorFrame();
        auto z = frames->depthFrame();
        if (!rgb || !z || z->width()!=640 || z->height()!=480 || z->dataSize()!=640*480*2) continue;
        double skew = std::abs(double(rgb->systemTimeStampUs())-double(z->systemTimeStampUs())) / 1000;
        if (!rgb->systemTimeStampUs() || !z->systemTimeStampUs() || skew > 50) continue;
        auto k = pipe.getCameraParam().rgbIntrinsic;
        if (k.width!=640 || k.height!=480 || !(k.fx>0 && k.fy>0 && z->getValueScale()>0)) continue;
        fprintf(out,"%u %f %f %f %f %f %f\n",rgb->dataSize(),z->getValueScale(),k.fx,k.fy,k.cx,k.cy,skew);
        fwrite(rgb->data(),1,rgb->dataSize(),out);
        fwrite(z->data(),1,z->dataSize(),out);
        fclose(out);
        pipe.stop();
        return 0;
    }
    throw std::runtime_error("No aligned 640x480 RGB/depth pair within 50 ms");
} catch (const ob::Error &e) {
    std::cerr << e.getMessage() << std::endl;
    return 1;
} catch (const std::exception &e) {
    std::cerr << e.what() << std::endl;
    return 1;
}
