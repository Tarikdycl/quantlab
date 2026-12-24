#ifndef QUANTLAB_STATISTICS_HPP
#define QUANTLAB_STATISTICS_HPP

#include <vector>

namespace quantlab {
    
    double mean(const std::vector<double>& values);

    std::vector<double> returns(const std::vector<double>& prices);

}

#endif