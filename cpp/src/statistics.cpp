#include "statistics.hpp"
#include <stdexcept>

namespace quantlab {

    double mean(const std::vector<double>& values){

        if(values.empty()){
            throw std::invalid_argument("Empty vector");
        }

        double sum = 0.0;

        for (double value : values){
            sum += value;
        }

        return sum / values.size();
    }

    std::vector<double> returns(
        const std::vector<double>& prices
    ){

        std::vector<double> result;

        for (int i){

        }
    }
}