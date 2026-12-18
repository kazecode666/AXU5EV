function [c,record] = read_motor_protection(file,c)
% Strict, ordered text avoids unit conversion and duplicate or ignored keys.
assert(isStringScalar(file) || ischar(file) && isrow(file),'Motor:Profile','Expected a protection file path');
assert(isfile(file),'Motor:Profile','Protection file missing');
lines=splitlines(string(fileread(file)));
if lines(end)=="", lines(end)=[]; end
assert(numel(lines)==6,'Motor:Profile','Expected exactly six protection lines');
assert(lines(1)=="AXU5EV-MBDL4-AN706-AQM30B2-parallel-ABI51X-v1",'Motor:Profile','Wrong bench or schema');
assert(lines(2)==string(jsonencode(c)),'Motor:Profile','Daily parameter snapshot mismatch');
record=char(lines(3));
assert(~isempty(regexp(record,'^(reviewed|offline):[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$','once')), ...
    'Motor:Profile','Missing reviewed bench record ID');
keys={'i_trip','v_trip','v_margin'};
units={'Apeak','mm/s','mm/s'};
for k=1:3
    pattern=['^' keys{k} '=([0-9]+(?:\.[0-9]+)?) ' units{k} '$'];
    token=regexp(char(lines(k+3)),pattern,'tokens','once');
    assert(~isempty(token),'Motor:Profile','Invalid field or unit for %s',keys{k});
    value=str2double(token{1});
    assert(isfinite(value) && value>0,'Motor:Profile','Invalid protection value for %s',keys{k});
    c.(keys{k})=value;
end
end
