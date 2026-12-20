% 兼容旧外部初始化；参数只在simulation/closed_loop/parameters/init_AXU5EV定义。
AXU5EV_Legacy_Root=fileparts(fileparts(mfilename('fullpath')));
addpath(fullfile(AXU5EV_Legacy_Root,'simulation'));
axu5ev_simulation_paths(AXU5EV_Legacy_Root);
init_AXU5EV;
